from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from audit.models import AccessAction, AccessLog


def _get_ip_and_agent(request):
    if not request:
        return None, ""
    ip_address = request.META.get("HTTP_X_FORWARDED_FOR")
    if ip_address:
        ip_address = ip_address.split(",")[0].strip()
    else:
        ip_address = request.META.get("REMOTE_ADDR")
    user_agent = request.META.get("HTTP_USER_AGENT", "")[:255]
    return ip_address, user_agent


@receiver(user_logged_in)
def log_login(sender, request, user, **kwargs):
    ip_address, user_agent = _get_ip_and_agent(request)
    AccessLog.objects.create(
        user=user,
        username=user.username,
        action=AccessAction.LOGIN,
        ip_address=ip_address,
        user_agent=user_agent,
    )


@receiver(user_logged_out)
def log_logout(sender, request, user, **kwargs):
    if not user:
        return
    ip_address, user_agent = _get_ip_and_agent(request)
    AccessLog.objects.create(
        user=user,
        username=user.username,
        action=AccessAction.LOGOUT,
        ip_address=ip_address,
        user_agent=user_agent,
    )


@receiver(user_login_failed)
def log_login_failed(sender, credentials, request, **kwargs):
    username = ""
    if credentials:
        username = credentials.get("username", "")[:150]
    ip_address, user_agent = _get_ip_and_agent(request)
    AccessLog.objects.create(
        user=None,
        username=username,
        action=AccessAction.FAILED,
        ip_address=ip_address,
        user_agent=user_agent,
    )
