from datetime import date

from django.test import TestCase
from rest_framework.test import APIClient

from core.posts.models import Posts
from core.user.models import User
from core.veterinary.models import Organ, Specie, System

SENSIVEIS = {
    "password", "recover_password_token", "verification_token", "passage_id",
    "is_superuser", "is_staff", "groups", "user_permissions", "last_login",
}


def chaves(valor):
    if isinstance(valor, dict):
        for chave, item in valor.items():
            yield chave
            yield from chaves(item)
    elif isinstance(valor, list):
        for item in valor:
            yield from chaves(item)


class DadosSensiveisDoUsuarioTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("a@example.com", "senha-de-teste-1", is_verified=True)
        self.outro = User.objects.create_user("b@example.com", "senha-de-teste-2", is_verified=True)
        self.admin = User.objects.create_superuser("c@example.com", "senha-de-teste-3")
        system = System.objects.create(name="s", description="d")
        self.post = Posts.objects.create(
            date_analysis=date(2026, 1, 1), post_date=date(2026, 1, 1),
            species=Specie.objects.create(name="e", category="c"),
            organ=Organ.objects.create(name="o", description="d", system=system),
            autor_user=self.outro, name="n",
        )
        self.client = APIClient()

    def assert_sem_sensiveis(self, url):
        resposta = self.client.get(url)
        self.assertEqual(resposta.status_code, 200, url)
        self.assertEqual(SENSIVEIS & set(chaves(resposta.json())), set(), url)
        return resposta.json()

    def test_rotas_de_usuario_nao_expoem_dados_sensiveis(self):
        self.client.force_authenticate(self.user)
        for url in ("/api/users/", f"/api/users/{self.outro.id}/", "/api/users/me/"):
            self.assert_sem_sensiveis(url)

    def test_posts_publicos_mostram_so_id_e_email_do_autor(self):
        self.assert_sem_sensiveis("/api/posts/")
        dados = self.assert_sem_sensiveis(f"/api/posts/{self.post.id}/")
        self.assertEqual(dados["autor_user"], {"id": self.outro.id, "email": self.outro.email})

    def test_usuario_comum_nao_altera_usuarios(self):
        self.client.force_authenticate(self.user)
        for alvo in (self.user, self.outro):
            url = f"/api/users/{alvo.id}/"
            self.assertEqual(self.client.patch(url, {"email": "x@example.com"}).status_code, 403)
            self.assertEqual(self.client.delete(url).status_code, 403)

    def test_admin_altera_email_mas_nao_privilegios(self):
        self.client.force_authenticate(self.admin)
        resposta = self.client.patch(
            f"/api/users/{self.user.id}/", {"email": "novo@example.com", "is_superuser": True}, format="json"
        )
        self.assertEqual(resposta.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "novo@example.com")
        self.assertFalse(self.user.is_superuser)
