import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.utils import timezone

from core.user.models import User

CODE_LENGTH = 8
CODE_TTL = timedelta(minutes=15)
RESEND_INTERVAL = timedelta(minutes=1)
MAX_ATTEMPTS = 5

CODE_FIELDS = ["recover_password_token", "recover_password_sent_at", "recover_password_attempts"]


def issue_code(email):
    """Gera um código e devolve (usuário, código), ou None se não deve enviar.

    O banco guarda só o hash. O intervalo entre envios impede ganhar novas
    tentativas pedindo um código atrás do outro.
    """
    with transaction.atomic():
        user = User.objects.select_for_update().filter(email=email, is_active=True).first()
        if user is None:
            return None

        now = timezone.now()
        if user.recover_password_sent_at and now - user.recover_password_sent_at < RESEND_INTERVAL:
            return None

        code = "".join(secrets.choice("0123456789") for _ in range(CODE_LENGTH))
        user.recover_password_token = make_password(code)
        user.recover_password_sent_at = now
        user.recover_password_attempts = 0
        user.save(update_fields=CODE_FIELDS)
        return user, code


def check_code(user, code):
    """Confere o código. Chamar dentro de uma transação, com o usuário travado."""
    if not user.recover_password_token or not user.recover_password_sent_at:
        return False
    if timezone.now() - user.recover_password_sent_at > CODE_TTL:
        return False
    if user.recover_password_attempts >= MAX_ATTEMPTS:
        return False

    if check_password(str(code or ""), user.recover_password_token):
        return True

    user.recover_password_attempts += 1
    user.save(update_fields=["recover_password_attempts"])
    return False
