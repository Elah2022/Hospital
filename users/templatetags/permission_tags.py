from django import template

from users.models import DEFAULT_ROLE_PERMISSIONS, UserRole

register = template.Library()


@register.simple_tag(takes_context=True)
def can_access(context, module, action="V"):
    """
    Verifica si el usuario actual tiene permiso para una accion en un modulo.

    Uso en template:
        {% load permission_tags %}
        {% can_access "PACIENTES" "C" as can_create_patients %}
        {% if can_create_patients %}...{% endif %}

    Acciones: C=crear, E=editar, D=eliminar, V=ver
    """
    request = context.get("request")
    if not request or not hasattr(request, "user"):
        return False

    user = request.user
    if not user.is_authenticated:
        return False

    # Superusuarios tienen acceso total
    if user.is_superuser:
        return True

    # Obtener el rol efectivo del usuario
    role = user.get_effective_role() if hasattr(user, "get_effective_role") else user.role

    # Buscar permisos para este rol
    role_perms = DEFAULT_ROLE_PERMISSIONS.get(role, {})
    module_perms = role_perms.get(module, "")

    return action in module_perms


@register.simple_tag(takes_context=True)
def has_role(context, *roles):
    """
    Verifica si el usuario tiene alguno de los roles especificados.

    Uso en template:
        {% load permission_tags %}
        {% has_role "ADMIN" "RECEPTION" as is_admin_or_reception %}
        {% if is_admin_or_reception %}...{% endif %}
    """
    request = context.get("request")
    if not request or not hasattr(request, "user"):
        return False

    user = request.user
    if not user.is_authenticated:
        return False

    if user.is_superuser:
        return True

    role = user.get_effective_role() if hasattr(user, "get_effective_role") else user.role
    return role in roles


@register.simple_tag(takes_context=True)
def get_user_role(context):
    """
    Retorna el rol efectivo del usuario actual.

    Uso en template:
        {% load permission_tags %}
        {% get_user_role as user_role %}
        {{ user_role }}
    """
    request = context.get("request")
    if not request or not hasattr(request, "user"):
        return ""

    user = request.user
    if not user.is_authenticated:
        return ""

    if user.is_superuser:
        return "SUPERUSER"

    return user.get_effective_role() if hasattr(user, "get_effective_role") else user.role
