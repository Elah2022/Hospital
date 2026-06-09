"""
Chat movil para el personal (FASE 7 del ROADMAP).

Reusa el mismo modelo del chat web (ui.Conversation / ui.ChatMessage), que es
entre usuarios (User). Disponible para el personal con app: enfermera, doctor,
conserje. (El paciente no tiene cuenta de usuario, asi que su chat queda fuera
de esta fase.)
"""
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from patients.mobile_auth import get_user_from_token


def _require_staff(request):
    kind, obj = get_user_from_token(request)
    if kind != 'staff':
        return None, Response({'error': 'No autorizado'}, status=status.HTTP_403_FORBIDDEN)
    return obj, None


def _name(user):
    if not user:
        return 'Usuario'
    full = f"{user.first_name} {user.last_name}".strip()
    return full or user.username


def _photo(user, request):
    """Foto del empleado (MedicalStaff) o del paciente, URL absoluta."""
    if not user:
        return None
    try:
        from staff.models import MedicalStaff
        ms = MedicalStaff.objects.filter(user=user).only('photo').first()
        if ms and ms.photo:
            return request.build_absolute_uri(ms.photo.url)
    except Exception:
        pass
    return None


@api_view(['GET'])
@permission_classes([AllowAny])
def chat_conversations(request):
    """Conversaciones del usuario logueado."""
    user, err = _require_staff(request)
    if err:
        return err
    from ui.models import ConversationSetting
    settings_map = {s.conversation_id: s for s in ConversationSetting.objects.filter(user=user)}
    convs = user.conversations.prefetch_related('participants').order_by('-updated_at')
    data = []
    for c in convs:
        last = c.get_last_message()
        other = c.get_other_participant(user)
        st = settings_map.get(c.id)
        data.append({
            'id': c.id,
            'is_group': c.is_group,
            'name': c.name if c.is_group else _name(other),
            'foto': (None if c.is_group else _photo(other, request)),
            'last_message': (last.content if last else ''),
            'last_time': (last.created_at.isoformat() if last else None),
            'unread': c.get_unread_count(user),
            'muted': bool(st and st.muted),
            'favorite': bool(st and st.favorite),
            'archived': bool(st and st.archived),
            'blocked': bool(st and st.blocked),
        })
    return Response({'count': len(data), 'conversations': data})


@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
def chat_messages(request, conversation_id):
    """GET: mensajes. POST: enviar mensaje de texto."""
    user, err = _require_staff(request)
    if err:
        return err
    from ui.models import Conversation, ChatMessage
    from django.utils import timezone

    try:
        conv = Conversation.objects.get(id=conversation_id, participants=user)
    except Conversation.DoesNotExist:
        return Response({'error': 'Conversacion no encontrada'}, status=status.HTTP_404_NOT_FOUND)

    if request.method == 'POST':
        content = (request.data.get('content') or '').strip()
        att = request.FILES.get('attachment')
        mtype = request.data.get('message_type') or 'text'
        if not content and not att:
            return Response({'error': 'El mensaje esta vacio'}, status=status.HTTP_400_BAD_REQUEST)
        if att and mtype not in ('image', 'audio', 'file', 'video'):
            ct = (att.content_type or '')
            mtype = 'image' if ct.startswith('image') else 'video' if ct.startswith('video') else 'file'
        msg = ChatMessage.objects.create(
            conversation=conv, sender=user, content=content,
            message_type=(mtype if att else 'text'),
            attachment=att if att else None,
            attachment_name=(att.name if att else ''),
            group_id=(request.data.get('group_id') or ''),
        )
        conv.save(update_fields=['updated_at'])
        # Avisar por push al otro participante
        try:
            from patients.mobile_push import send_push_to_user
            preview = content or ('Imagen' if mtype == 'image' else 'Audio' if mtype == 'audio' else 'Adjunto')
            for p in conv.participants.exclude(id=user.id):
                send_push_to_user(p, _name(user), preview, data={'type': 'CHAT', 'conversation_id': conv.id})
        except Exception:
            pass
        return Response({'success': True, 'id': msg.id})

    # GET: marcar como leidos los que me enviaron + devolver mensajes (sin los ocultos para mi)
    ChatMessage.objects.filter(conversation=conv, is_read=False).exclude(sender=user).update(is_read=True)
    msgs = conv.messages.select_related('sender').exclude(hidden_for=user).order_by('created_at')[:200]
    data = []
    for m in msgs:
        url = None
        try:
            if m.attachment:
                url = request.build_absolute_uri(m.attachment.url)
        except Exception:
            url = None
        data.append({
            'id': m.id,
            'content': m.content,
            'message_type': m.message_type,
            'attachment': url,
            'attachment_name': m.attachment_name,
            'group_id': m.group_id,
            'deleted': m.deleted,
            'is_mine': (m.sender_id == user.id),
            'sender': _name(m.sender),
            'sender_foto': _photo(m.sender, request),
            'created_at': m.created_at.isoformat(),
            # Puede borrar para todos si es suyo y reciente (< 30 min)
            'can_delete_all': bool(m.sender_id == user.id and (timezone.now() - m.created_at).total_seconds() < 1800),
        })
    return Response({'count': len(data), 'messages': data})


@api_view(['GET'])
@permission_classes([AllowAny])
def chat_recipients(request):
    """Empleados con los que el personal puede iniciar una conversacion."""
    user, err = _require_staff(request)
    if err:
        return err
    from staff.models import MedicalStaff
    emps = (MedicalStaff.objects
            .filter(is_active=True, user__isnull=False, user__is_active=True)
            .exclude(user_id=user.id)
            .select_related('user', 'job_position__department')
            .order_by('first_name', 'last_name'))
    data = []
    for e in emps:
        name = f"{e.first_name} {e.last_name}".strip() or (e.user.get_full_name() or e.user.username)
        foto = None
        try:
            if e.photo:
                foto = request.build_absolute_uri(e.photo.url)
        except Exception:
            foto = None
        data.append({
            'user_id': e.user_id,
            'nombre': name,
            'foto': foto,
            'cargo': (e.job_title or e.staff_type or ''),
            'departamento': (e.job_position.department.name if e.job_position and e.job_position.department else ''),
        })
    return Response({'count': len(data), 'recipients': data})


@api_view(['POST'])
@permission_classes([AllowAny])
def chat_start(request):
    """Devuelve la conversacion directa existente; solo la CREA si create=True
    (al enviar el primer mensaje). Asi no quedan conversaciones vacias."""
    user, err = _require_staff(request)
    if err:
        return err
    from django.contrib.auth import get_user_model
    from ui.models import Conversation
    User = get_user_model()
    other = User.objects.filter(id=request.data.get('user_id')).first()
    if not other:
        return Response({'error': 'Usuario no encontrado'}, status=status.HTTP_404_NOT_FOUND)
    existing = (Conversation.objects.filter(is_group=False, participants=user)
                .filter(participants=other).first())
    if existing:
        return Response({'id': existing.id, 'existing': True})
    if not request.data.get('create'):
        # Solo abrir (sin crear): la conversacion se creara al enviar el 1er mensaje
        return Response({'id': None, 'pending': True})
    conv = Conversation.objects.create(is_group=False)
    conv.participants.add(user, other)
    return Response({'id': conv.id, 'existing': False})


@api_view(['POST'])
@permission_classes([AllowAny])
def chat_create_group(request):
    """Crea una conversacion de grupo con varios participantes."""
    user, err = _require_staff(request)
    if err:
        return err
    from django.contrib.auth import get_user_model
    from ui.models import Conversation
    User = get_user_model()
    name = (request.data.get('name') or '').strip() or 'Grupo'
    ids = request.data.get('participant_ids') or []
    conv = Conversation.objects.create(name=name, is_group=True)
    conv.participants.add(user)
    for pid in ids:
        u = User.objects.filter(id=pid).first()
        if u:
            conv.participants.add(u)
    return Response({'id': conv.id})


@api_view(['POST', 'DELETE'])
@permission_classes([AllowAny])
def chat_delete(request, conversation_id):
    """Sale/borra la conversacion para el usuario (lo quita de participantes)."""
    user, err = _require_staff(request)
    if err:
        return err
    from ui.models import Conversation
    conv = Conversation.objects.filter(id=conversation_id, participants=user).first()
    if not conv:
        return Response({'error': 'No encontrada'}, status=status.HTTP_404_NOT_FOUND)
    conv.participants.remove(user)
    if conv.participants.count() == 0:
        conv.delete()
    return Response({'success': True})


@api_view(['GET'])
@permission_classes([AllowAny])
def chat_departments(request):
    """Departamentos con la cantidad de empleados (para iniciar un grupo)."""
    user, err = _require_staff(request)
    if err:
        return err
    from departments.models import Department
    from staff.models import MedicalStaff
    data = []
    for d in Department.objects.filter(is_active=True).order_by('name'):
        member_ids = list(MedicalStaff.objects
                          .filter(job_position__department=d, is_active=True, user__isnull=False, user__is_active=True)
                          .values_list('user_id', flat=True))
        if not member_ids:
            continue
        data.append({'id': d.id, 'nombre': d.name, 'miembros': len(member_ids), 'user_ids': member_ids})
    return Response({'count': len(data), 'departments': data})


@api_view(['POST'])
@permission_classes([AllowAny])
def chat_action(request, conversation_id):
    """Acciones sobre la conversacion: silenciar, favorito, archivar, bloquear, vaciar."""
    user, err = _require_staff(request)
    if err:
        return err
    from ui.models import Conversation, ConversationSetting, ChatMessage
    conv = Conversation.objects.filter(id=conversation_id, participants=user).first()
    if not conv:
        return Response({'error': 'No encontrada'}, status=status.HTTP_404_NOT_FOUND)
    action = request.data.get('action')
    if action == 'clear':
        ChatMessage.objects.filter(conversation=conv).delete()
        return Response({'success': True})
    st, _ = ConversationSetting.objects.get_or_create(user=user, conversation=conv)
    field = {'mute': 'muted', 'favorite': 'favorite', 'archive': 'archived', 'block': 'blocked'}.get(action)
    if not field:
        return Response({'error': 'Accion invalida'}, status=status.HTTP_400_BAD_REQUEST)
    setattr(st, field, not getattr(st, field))
    st.save(update_fields=[field, 'updated_at'])
    return Response({'success': True, field: getattr(st, field)})


@api_view(['GET'])
@permission_classes([AllowAny])
def chat_info(request, conversation_id):
    """Info de la conversacion: participantes (con foto) + preferencias."""
    user, err = _require_staff(request)
    if err:
        return err
    from ui.models import Conversation, ConversationSetting
    conv = Conversation.objects.filter(id=conversation_id, participants=user).prefetch_related('participants').first()
    if not conv:
        return Response({'error': 'No encontrada'}, status=status.HTTP_404_NOT_FOUND)
    parts = [{
        'id': p.id,
        'nombre': _name(p),
        'foto': _photo(p, request),
        'soy_yo': (p.id == user.id),
    } for p in conv.participants.all()]
    st = ConversationSetting.objects.filter(user=user, conversation=conv).first()
    return Response({
        'id': conv.id,
        'is_group': conv.is_group,
        'name': conv.name if conv.is_group else _name(conv.get_other_participant(user)),
        'participants': parts,
        'muted': bool(st and st.muted),
        'favorite': bool(st and st.favorite),
        'archived': bool(st and st.archived),
        'blocked': bool(st and st.blocked),
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def chat_message_delete(request, message_id):
    """Borra un mensaje: scope='me' (ocultar para mi) o 'all' (para todos, si es propio y reciente)."""
    user, err = _require_staff(request)
    if err:
        return err
    from django.utils import timezone
    from ui.models import ChatMessage
    m = ChatMessage.objects.filter(id=message_id, conversation__participants=user).first()
    if not m:
        return Response({'error': 'No encontrado'}, status=status.HTTP_404_NOT_FOUND)
    scope = request.data.get('scope', 'me')
    # Si es parte de un album (group_id), aplica a TODO el grupo (no imagen por imagen)
    if m.group_id:
        targets = list(ChatMessage.objects.filter(conversation=m.conversation, group_id=m.group_id))
    else:
        targets = [m]
    if scope == 'all':
        if m.sender_id != user.id or (timezone.now() - m.created_at).total_seconds() >= 1800:
            return Response({'error': 'Solo puedes eliminar para todos tus mensajes de los ultimos 30 minutos.'}, status=status.HTTP_403_FORBIDDEN)
        for t in targets:
            t.deleted = True
            t.content = ''
            t.attachment = None
            t.attachment_name = ''
            t.message_type = 'text'
            t.save(update_fields=['deleted', 'content', 'attachment', 'attachment_name', 'message_type'])
        return Response({'success': True, 'deleted': True})
    for t in targets:
        t.hidden_for.add(user)
    return Response({'success': True})


@api_view(['POST'])
@permission_classes([AllowAny])
def chat_forward(request, message_id):
    """Reenvia un mensaje a otra conversacion."""
    user, err = _require_staff(request)
    if err:
        return err
    from ui.models import ChatMessage, Conversation
    m = ChatMessage.objects.filter(id=message_id, conversation__participants=user).first()
    if not m:
        return Response({'error': 'No encontrado'}, status=status.HTTP_404_NOT_FOUND)
    target = Conversation.objects.filter(id=request.data.get('conversation_id'), participants=user).first()
    if not target:
        return Response({'error': 'Conversacion destino no valida'}, status=status.HTTP_404_NOT_FOUND)
    new = ChatMessage.objects.create(
        conversation=target, sender=user, content=m.content,
        message_type=m.message_type, attachment=m.attachment, attachment_name=m.attachment_name,
    )
    target.save(update_fields=['updated_at'])
    return Response({'success': True, 'id': new.id})
