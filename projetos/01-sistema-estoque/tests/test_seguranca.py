"""Testes de autenticação e proteção das operações administrativas."""

import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from main import app


TOKEN = "chave-de-teste-com-mais-de-trinta-e-dois-caracteres"


class TestSegurancaAPI(unittest.TestCase):
    def setUp(self):
        self.auth_env = patch.dict(os.environ, {"API_ADMIN_TOKEN": TOKEN})
        self.auth_env.start()
        self.addCleanup(self.auth_env.stop)
        self.client = TestClient(app)

    def test_consultas_publicas_continuam_acessiveis(self):
        resposta = self.client.get("/")
        self.assertEqual(resposta.status_code, 200)

    def test_operacoes_administrativas_exigem_autenticacao(self):
        casos = [
            ("POST", "/produtos/", {"nome": "Teste", "descricao": None, "preco": 10, "quantidade": 1}),
            ("PUT", "/produtos/1", {"nome": "Teste", "descricao": None, "preco": 10}),
            ("DELETE", "/produtos/1", None),
            ("POST", "/movimentacoes/entrada", {"produto_id": 1, "quantidade": 1}),
            ("POST", "/movimentacoes/saida", {"produto_id": 1, "quantidade": 1}),
        ]

        for metodo, rota, corpo in casos:
            with self.subTest(metodo=metodo, rota=rota):
                resposta = self.client.request(metodo, rota, json=corpo)
                self.assertEqual(resposta.status_code, 401)
                self.assertEqual(resposta.json()["erro"]["codigo"], "erro_http")
                self.assertEqual(resposta.headers.get("www-authenticate"), "Bearer")

    def test_chave_incorreta_e_rejeitada(self):
        resposta = self.client.post(
            "/produtos/",
            headers={"Authorization": "Bearer chave-incorreta"},
            json={"nome": "Teste", "descricao": None, "preco": 10, "quantidade": 1},
        )
        self.assertEqual(resposta.status_code, 401)

    def test_chave_ausente_no_servidor_bloqueia_operacoes(self):
        with patch.dict(os.environ, {"API_ADMIN_TOKEN": "curta"}):
            resposta = self.client.post(
                "/produtos/",
                headers={"Authorization": f"Bearer {TOKEN}"},
                json={"nome": "Teste", "descricao": None, "preco": 10, "quantidade": 1},
            )

        self.assertEqual(resposta.status_code, 503)
        self.assertNotIn("curta", resposta.text)

    def test_swagger_documenta_autenticacao_bearer(self):
        esquema = self.client.get("/openapi.json").json()
        seguranca = esquema["components"]["securitySchemes"]
        self.assertIn("HTTPBearer", seguranca)
        operacao = esquema["paths"]["/produtos/"]["post"]
        self.assertTrue(operacao["security"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
