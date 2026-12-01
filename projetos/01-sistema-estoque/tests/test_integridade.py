"""Testes de integridade das movimentações usando banco transacional simulado.

Estes testes verificam o comportamento das rotas sem conectar ao PostgreSQL
de produção. As constraints reais do PostgreSQL também são conferidas no
arquivo schema.sql, mas sua execução efetiva exige um banco de testes próprio.
"""
import copy
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from main import app
from test_operacoes import BancoEmMemoria, CursorEmMemoria


class BancoTransacional(BancoEmMemoria):
    """Simula commit/rollback e a FK ON DELETE SET NULL."""

    def __init__(self):
        super().__init__()
        self.snapshot = None
        self.falhar_ao_gravar_historico = False

    def __enter__(self):
        self.snapshot = (
            copy.deepcopy(self.produtos),
            copy.deepcopy(self.movimentacoes),
            self.proximo_produto,
            self.proxima_movimentacao,
        )
        return self

    def __exit__(self, tipo, valor, traceback):
        if tipo is not None:
            (
                self.produtos,
                self.movimentacoes,
                self.proximo_produto,
                self.proxima_movimentacao,
            ) = self.snapshot
        self.snapshot = None
        return False

    def cursor(self):
        return CursorIntegridade(self)


class CursorIntegridade(CursorEmMemoria):
    def execute(self, consulta, parametros=None):
        sql = " ".join(consulta.lower().split())

        # Simula uma falha depois da atualização do estoque, mas antes
        # de inserir o histórico. A transação deve desfazer a atualização.
        if (
            self.banco.falhar_ao_gravar_historico
            and sql.startswith("insert into movimentacoes_estoque")
        ):
            raise RuntimeError("Falha simulada ao gravar histórico.")

        super().execute(consulta, parametros)

        # Reproduz o comportamento da chave estrangeira:
        # ao excluir o produto, mantém o histórico e define produto_id como NULL.
        if sql.startswith("delete from produtos") and self.resultado is not None:
            produto_id = self.resultado[0]
            self.banco.movimentacoes = [
                (item[0], None, *item[2:]) if item[1] == produto_id else item
                for item in self.banco.movimentacoes
            ]


class TestIntegridade(unittest.TestCase):
    def setUp(self):
        token = "chave-de-teste-com-mais-de-trinta-e-dois-caracteres"
        self.auth_env = patch.dict(os.environ, {"API_ADMIN_TOKEN": token})
        self.auth_env.start()
        self.addCleanup(self.auth_env.stop)
        self.banco = BancoTransacional()
        self.patcher_produtos = patch("routers.produtos.conectar_banco", self.conectar)
        self.patcher_movimentacoes = patch("routers.movimentacoes.conectar_banco", self.conectar)
        self.patcher_produtos.start()
        self.patcher_movimentacoes.start()
        self.addCleanup(self.patcher_produtos.stop)
        self.addCleanup(self.patcher_movimentacoes.stop)
        self.client = TestClient(
            app,
            raise_server_exceptions=False,
            headers={"Authorization": "Bearer chave-de-teste-com-mais-de-trinta-e-dois-caracteres"},
        )

    def conectar(self):
        return self.banco

    def cadastrar(self, quantidade=10):
        resposta = self.client.post("/produtos/", json={
            "nome": "Produto de teste",
            "descricao": "Unidade",
            "preco": "10.00",
            "quantidade": quantidade,
        })
        self.assertEqual(resposta.status_code, 201)
        return resposta.json()

    def test_estoque_nunca_fica_negativo(self):
        produto = self.cadastrar(quantidade=3)

        primeira_saida = self.client.post("/movimentacoes/saida", json={
            "produto_id": produto["id"], "quantidade": 2
        })
        segunda_saida = self.client.post("/movimentacoes/saida", json={
            "produto_id": produto["id"], "quantidade": 2
        })

        self.assertEqual(primeira_saida.status_code, 201)
        self.assertEqual(segunda_saida.status_code, 409)
        self.assertEqual(self.banco.produtos[produto["id"]]["quantidade"], 1)
        self.assertGreaterEqual(self.banco.produtos[produto["id"]]["quantidade"], 0)

    def test_movimentacoes_mantem_estoque_e_historico_consistentes(self):
        produto = self.cadastrar(quantidade=8)

        entrada = self.client.post("/movimentacoes/entrada", json={
            "produto_id": produto["id"], "quantidade": 5
        })
        saida = self.client.post("/movimentacoes/saida", json={
            "produto_id": produto["id"], "quantidade": 4
        })

        self.assertEqual(entrada.status_code, 201)
        self.assertEqual(saida.status_code, 201)
        self.assertEqual(entrada.json()["estoque_apos_movimentacao"], 13)
        self.assertEqual(saida.json()["estoque_apos_movimentacao"], 9)
        self.assertEqual(self.banco.produtos[produto["id"]]["quantidade"], 9)

        historico = self.client.get("/movimentacoes/").json()
        self.assertEqual(len(historico), 2)
        self.assertEqual(
            {item["tipo"]: item["estoque_apos_movimentacao"] for item in historico},
            {"entrada": 13, "saida": 9},
        )

    def test_rollback_reverte_estoque_se_historico_falhar(self):
        produto = self.cadastrar(quantidade=7)
        self.banco.falhar_ao_gravar_historico = True

        resposta = self.client.post("/movimentacoes/entrada", json={
            "produto_id": produto["id"], "quantidade": 6
        })

        self.assertEqual(resposta.status_code, 500)
        self.assertEqual(self.banco.produtos[produto["id"]]["quantidade"], 7)
        self.assertEqual(self.banco.movimentacoes, [])

    def test_historico_e_preservado_apos_excluir_produto(self):
        produto = self.cadastrar(quantidade=4)
        movimento = self.client.post("/movimentacoes/entrada", json={
            "produto_id": produto["id"], "quantidade": 3
        })
        self.assertEqual(movimento.status_code, 201)

        exclusao = self.client.delete(f"/produtos/{produto['id']}")
        self.assertEqual(exclusao.status_code, 204)

        historico = self.client.get("/movimentacoes/").json()
        self.assertEqual(len(historico), 1)
        self.assertIsNone(historico[0]["produto_id"])
        self.assertEqual(historico[0]["produto_nome"], "Produto de teste")
        self.assertEqual(historico[0]["quantidade"], 3)
        self.assertEqual(historico[0]["estoque_apos_movimentacao"], 7)

    def test_schema_define_restricoes_de_integridade(self):
        caminho_schema = Path(__file__).resolve().parents[1] / "sql" / "schema.sql"
        schema = caminho_schema.read_text(encoding="utf-8").lower()

        self.assertIn("check (quantidade >= 0)", schema)
        self.assertIn("check (quantidade > 0)", schema)
        self.assertIn("check (estoque_apos_movimentacao >= 0)", schema)
        self.assertIn("on delete set null", schema)


if __name__ == "__main__":
    unittest.main()
