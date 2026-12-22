from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from core.user.models import User
from core.user.recovery import MAX_ATTEMPTS

NOVA_SENHA = "Lamina-nova-2026"


class RecuperacaoDeSenhaTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("a@example.com", "senha-antiga-1")
        self.client = APIClient()
        patcher = patch("core.user.views.recover_password_code.delay")
        self.delay = patcher.start()
        self.addCleanup(patcher.stop)

    def pedir(self, email="a@example.com"):
        resposta = self.client.post("/api/users/forget/", {"email": email}, format="json")
        self.assertEqual(resposta.status_code, 200)
        return self.delay.call_args.args[1] if self.delay.called else None

    def recuperar(self, code, password=NOVA_SENHA, email="a@example.com"):
        return self.client.post(
            "/api/users/recover/", {"email": email, "code": code, "password": password}, format="json"
        ).status_code

    def errado(self, code):
        return "00000000" if code != "00000000" else "11111111"

    def test_codigo_certo_troca_a_senha_uma_vez(self):
        code = self.pedir()
        self.assertRegex(code, r"^\d{8}$")
        self.assertEqual(self.recuperar(code), 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NOVA_SENHA))
        self.assertEqual(self.recuperar(code), 400)

    def test_banco_nao_guarda_o_codigo_em_texto(self):
        code = self.pedir()
        self.user.refresh_from_db()
        self.assertNotIn(code, self.user.recover_password_token)

    def test_codigo_vence(self):
        code = self.pedir()
        User.objects.update(recover_password_sent_at=timezone.now() - timedelta(minutes=16))
        self.assertEqual(self.recuperar(code), 400)

    def test_limite_de_tentativas_bloqueia_ate_o_codigo_certo(self):
        code = self.pedir()
        for _ in range(MAX_ATTEMPTS):
            self.assertEqual(self.recuperar(self.errado(code)), 400)
        self.assertEqual(self.recuperar(code), 400)

    def test_novo_pedido_seguido_nao_renova_tentativas(self):
        code = self.pedir()
        for _ in range(MAX_ATTEMPTS):
            self.recuperar(self.errado(code))
        self.pedir()
        self.assertEqual(self.delay.call_count, 1)
        self.assertEqual(self.recuperar(code), 400)

    def test_depois_do_intervalo_vale_so_o_codigo_novo(self):
        antigo = self.pedir()
        User.objects.update(recover_password_sent_at=timezone.now() - timedelta(minutes=2))
        novo = self.pedir()
        self.assertEqual(self.delay.call_count, 2)
        if antigo != novo:
            self.assertEqual(self.recuperar(antigo), 400)
        self.assertEqual(self.recuperar(novo), 200)

    def test_senha_fraca_nao_gasta_o_codigo(self):
        code = self.pedir()
        self.assertEqual(self.recuperar(code, "123"), 400)
        self.assertEqual(self.recuperar(code), 200)

    def test_email_sem_conta_tem_a_mesma_resposta(self):
        self.pedir("ninguem@example.com")
        self.delay.assert_not_called()
        self.assertEqual(self.recuperar("12345678", email="ninguem@example.com"), 400)

    def test_entradas_invalidas_nao_derrubam_a_api(self):
        self.pedir()
        for code in (None, 12345678, ["1"], ""):
            self.assertEqual(self.recuperar(code), 400)
