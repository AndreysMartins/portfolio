import os
import unittest
from unittest.mock import patch

import psycopg
from fastapi import FastAPI
from fastapi.testclient import TestClient

from main import app


class TestTratamentoDeErros(unittest.TestCase):
    def setUp(self):
        self.token = "chave-de-teste-com-mais-de-trinta-e-dois-caracteres"
        self.auth_env = patch.dict(os.environ, {"API_ADMIN_TOKEN": self.token})
        self.auth_env.start()
        self.addCleanup(self.auth_env.stop)
        self.client = TestClient(
            app,
            headers={"Authorization": f"Bearer {self.token}"},
        )

    def test_entrada_invalida_tem_resposta_padronizada(self):
        resposta = self.client.post(
            "/produtos/",
            json={
                "nome": "   ",
                "descricao": "Produto de teste",
                "preco": 10,
                "quantidade": 2,
            },
        )

        self.assertEqual(resposta.status_code, 422)
        corpo = resposta.json()
        self.assertEqual(corpo["erro"]["codigo"], "requisicao_invalida")
        self.assertIn("mensagem", corpo["erro"])
        self.assertTrue(corpo["erro"]["campos"])
        self.assertNotIn("input", resposta.text)

    def test_quantidade_negativa_e_rejeitada(self):
        resposta = self.client.post(
            "/movimentacoes/entrada",
            json={"produto_id": 1, "quantidade": -3},
        )

        self.assertEqual(resposta.status_code, 422)
        self.assertEqual(resposta.json()["erro"]["codigo"], "requisicao_invalida")

    def test_identificador_negativo_na_url_e_rejeitado(self):
        resposta = self.client.get("/produtos/-1")
        self.assertEqual(resposta.status_code, 422)
        self.assertEqual(resposta.json()["erro"]["codigo"], "requisicao_invalida")

    def test_busca_apenas_com_espacos_e_rejeitada(self):
        resposta_produtos = self.client.get("/produtos/", params={"busca": "   "})
        resposta_movimentacoes = self.client.get(
            "/movimentacoes/", params={"produto_nome": "   "}
        )

        self.assertEqual(resposta_produtos.status_code, 400)
        self.assertEqual(resposta_movimentacoes.status_code, 400)
        self.assertIn("erro", resposta_produtos.json())
        self.assertIn("erro", resposta_movimentacoes.json())

    def test_parametro_de_consulta_invalido_e_padronizado(self):
        resposta = self.client.get("/produtos/?limite=abc")

        self.assertEqual(resposta.status_code, 422)
        self.assertEqual(resposta.json()["erro"]["codigo"], "requisicao_invalida")

    def test_recurso_inexistente_tem_erro_padronizado(self):
        resposta = self.client.get("/produtos/999999")

        self.assertEqual(resposta.status_code, 404)
        self.assertEqual(resposta.json()["erro"]["codigo"], "recurso_nao_encontrado")
        self.assertEqual(resposta.json()["erro"]["mensagem"], "Produto não encontrado.")

    def test_falha_de_conexao_retorna_503_sem_detalhes_internos(self):
        detalhe_interno = "senha=segredo host=servidor-interno"
        with patch(
            "routers.produtos.conectar_banco",
            side_effect=psycopg.OperationalError(detalhe_interno),
        ):
            resposta = self.client.get("/produtos/")

        self.assertEqual(resposta.status_code, 503)
        self.assertEqual(resposta.json()["erro"]["codigo"], "banco_indisponivel")
        self.assertNotIn("segredo", resposta.text)
        self.assertNotIn("servidor-interno", resposta.text)

    def test_erro_do_postgresql_nao_expoe_sql_ou_detalhes(self):
        detalhe_interno = "SQL interno e senha=segredo"
        with patch(
            "routers.produtos.conectar_banco",
            side_effect=psycopg.Error(detalhe_interno),
        ):
            resposta = self.client.get("/produtos/")

        self.assertEqual(resposta.status_code, 500)
        self.assertEqual(resposta.json()["erro"]["codigo"], "erro_banco_dados")
        self.assertNotIn("SQL interno", resposta.text)
        self.assertNotIn("segredo", resposta.text)

    def test_excecao_inesperada_nao_expoe_rastreamento(self):
        def rota_com_falha():
            raise RuntimeError("caminho interno e token=segredo")

        app.add_api_route(
            "/_teste/erro-interno",
            rota_com_falha,
            methods=["GET"],
        )
        try:
            cliente = TestClient(
                app,
                raise_server_exceptions=False,
                headers={"Authorization": f"Bearer {self.token}"},
            )
            resposta = cliente.get("/_teste/erro-interno")
        finally:
            app.router.routes = [
                rota for rota in app.router.routes
                if getattr(rota, "endpoint", None) is not rota_com_falha
            ]

        self.assertEqual(resposta.status_code, 500)
        self.assertEqual(resposta.json()["erro"]["codigo"], "erro_interno")
        self.assertNotIn("token", resposta.text)
        self.assertNotIn("caminho interno", resposta.text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
