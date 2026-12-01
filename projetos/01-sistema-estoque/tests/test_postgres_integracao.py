"""Testes de integração das constraints e transações reais do PostgreSQL.

Execute com RUN_POSTGRES_INTEGRATION=1. Por segurança, este arquivo só aceita
conectar ao banco isolado sistema_estoque_testes, nunca ao banco da aplicação.
"""
import os
import unittest
from datetime import date
from uuid import uuid4

import psycopg
from dotenv import load_dotenv

load_dotenv()


BANCO_PERMITIDO = "sistema_estoque_testes"
EXECUTAR = os.getenv("RUN_POSTGRES_INTEGRATION") == "1"


@unittest.skipUnless(
    EXECUTAR,
    "Defina RUN_POSTGRES_INTEGRATION=1 para executar os testes no PostgreSQL isolado.",
)
class TestPostgreSQLIntegridade(unittest.TestCase):
    def setUp(self):
        self.conexao = psycopg.connect(
            host=os.getenv("DB_HOST"),
            port=os.getenv("DB_PORT"),
            dbname=BANCO_PERMITIDO,
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            autocommit=True,
        )
        banco_real = self.conexao.execute("SELECT current_database()").fetchone()[0]
        if banco_real != BANCO_PERMITIDO:
            self.conexao.close()
            self.fail("Proteção: conexão fora do banco de testes.")
        self.nome = f"Teste integração {uuid4().hex[:12]}"

    def tearDown(self):
        if self.conexao and not self.conexao.closed:
            self.conexao.execute(
                "DELETE FROM movimentacoes_estoque WHERE produto_nome = %s",
                (self.nome,),
            )
            self.conexao.execute("DELETE FROM produtos WHERE nome = %s", (self.nome,))
            self.conexao.close()

    def criar_produto(self, quantidade=10, preco="10.00", descricao="Unidade"):
        return self.conexao.execute(
            """
            INSERT INTO produtos (nome, descricao, preco, quantidade)
            VALUES (%s, %s, %s, %s)
            RETURNING id
            """,
            (self.nome, descricao, preco, quantidade),
        ).fetchone()[0]

    def test_schema_tem_constraints_e_indices_esperados(self):
        definicoes = [
            row[0] for row in self.conexao.execute(
                """
                SELECT pg_get_constraintdef(oid)
                FROM pg_constraint
                WHERE conrelid = 'public.produtos'::regclass
                  AND contype = 'c'
                """
            ).fetchall()
        ]
        self.assertTrue(any("preco >" in definicao for definicao in definicoes))
        self.assertTrue(any("quantidade >=" in definicao for definicao in definicoes))

        indices = {
            row[0] for row in self.conexao.execute(
                """
                SELECT indexname
                FROM pg_indexes
                WHERE schemaname = 'public'
                  AND tablename = 'movimentacoes_estoque'
                """
            ).fetchall()
        }
        self.assertIn("idx_movimentacoes_produto_data_id", indices)
        self.assertIn("idx_movimentacoes_data_id", indices)
        self.assertNotIn("idx_movimentacoes_produto_data", indices)

    def test_postgresql_bloqueia_estoque_negativo(self):
        with self.assertRaises(psycopg.errors.CheckViolation):
            self.criar_produto(quantidade=-1)

    def test_postgresql_bloqueia_preco_zero(self):
        with self.assertRaises(psycopg.errors.CheckViolation):
            self.criar_produto(preco="0.00")

    def test_postgresql_bloqueia_movimentacoes_invalidas(self):
        produto_id = self.criar_produto()
        casos = [
            ("entrada", 0, 10),
            ("erro", 1, 10),
            ("saida", 1, -1),
        ]
        for tipo, quantidade, saldo in casos:
            with self.subTest(tipo=tipo, quantidade=quantidade, saldo=saldo):
                with self.assertRaises(psycopg.errors.CheckViolation):
                    self.conexao.execute(
                        """
                        INSERT INTO movimentacoes_estoque
                            (produto_id, produto_nome, tipo, quantidade,
                             estoque_apos_movimentacao)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        (produto_id, self.nome, tipo, quantidade, saldo),
                    )

    def test_indice_impede_produto_duplicado_ignorando_caixa_e_espacos(self):
        self.criar_produto(descricao="Caixa   grande")
        with self.assertRaises(psycopg.errors.UniqueViolation):
            self.conexao.execute(
                """
                INSERT INTO produtos (nome, descricao, preco, quantidade)
                VALUES (%s, %s, %s, %s)
                """,
                (self.nome.upper(), "  caixa grande  ", "10.00", 2),
            )

    def test_exclusao_preserva_historico_e_anula_chave_estrangeira(self):
        produto_id = self.criar_produto()
        movimento_id = self.conexao.execute(
            """
            INSERT INTO movimentacoes_estoque
                (produto_id, produto_nome, tipo, quantidade, estoque_apos_movimentacao)
            VALUES (%s, %s, 'entrada', 2, 12)
            RETURNING id
            """,
            (produto_id, self.nome),
        ).fetchone()[0]

        self.conexao.execute("DELETE FROM produtos WHERE id = %s", (produto_id,))
        historico = self.conexao.execute(
            """
            SELECT produto_id, produto_nome, quantidade, estoque_apos_movimentacao
            FROM movimentacoes_estoque WHERE id = %s
            """,
            (movimento_id,),
        ).fetchone()

        self.assertEqual(historico, (None, self.nome, 2, 12))

    def test_transacao_real_reverte_atualizacao_se_historico_falhar(self):
        produto_id = self.criar_produto(quantidade=10)

        with self.assertRaises(psycopg.errors.CheckViolation):
            with self.conexao.transaction():
                self.conexao.execute(
                    "UPDATE produtos SET quantidade = 16 WHERE id = %s",
                    (produto_id,),
                )
                self.conexao.execute(
                    """
                    INSERT INTO movimentacoes_estoque
                        (produto_id, produto_nome, tipo, quantidade,
                         estoque_apos_movimentacao)
                    VALUES (%s, %s, 'entrada', 0, 16)
                    """,
                    (produto_id, self.nome),
                )

        saldo = self.conexao.execute(
            "SELECT quantidade FROM produtos WHERE id = %s",
            (produto_id,),
        ).fetchone()[0]
        self.assertEqual(saldo, 10)


@unittest.skipUnless(
    EXECUTAR,
    "Defina RUN_POSTGRES_INTEGRATION=1 para executar os testes no PostgreSQL isolado.",
)
class TestPostgreSQLPaginacaoFiltros(unittest.TestCase):
    """Valida as rotas de listagem contra o PostgreSQL de testes real."""

    def setUp(self):
        from unittest.mock import patch

        from fastapi.testclient import TestClient
        from main import app

        self.conexao = psycopg.connect(
            host=os.getenv("DB_HOST"),
            port=os.getenv("DB_PORT"),
            dbname=BANCO_PERMITIDO,
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            autocommit=True,
        )
        banco_real = self.conexao.execute("SELECT current_database()").fetchone()[0]
        if banco_real != BANCO_PERMITIDO:
            self.conexao.close()
            self.fail("Proteção: conexão fora do banco de testes.")

        self.prefixo = f"Teste pagina {uuid4().hex[:10]}"

        def conectar_banco_teste():
            return psycopg.connect(
                host=os.getenv("DB_HOST"),
                port=os.getenv("DB_PORT"),
                dbname=BANCO_PERMITIDO,
                user=os.getenv("DB_USER"),
                password=os.getenv("DB_PASSWORD"),
            )

        self.patch_produtos = patch("routers.produtos.conectar_banco", conectar_banco_teste)
        self.patch_movimentacoes = patch("routers.movimentacoes.conectar_banco", conectar_banco_teste)
        self.patch_relatorios = patch("routers.relatorios.conectar_banco", conectar_banco_teste)
        self.patch_produtos.start()
        self.patch_movimentacoes.start()
        self.patch_relatorios.start()
        self.addCleanup(self.patch_produtos.stop)
        self.addCleanup(self.patch_movimentacoes.stop)
        self.addCleanup(self.patch_relatorios.stop)

        self.auth_env = patch.dict(
            os.environ,
            {"API_ADMIN_TOKEN": "chave-de-teste-com-mais-de-trinta-e-dois-caracteres"},
        )
        self.auth_env.start()
        self.addCleanup(self.auth_env.stop)
        self.client = TestClient(
            app,
            headers={"Authorization": "Bearer chave-de-teste-com-mais-de-trinta-e-dois-caracteres"},
        )
        self.produtos = []
        for indice in range(3):
            resposta = self.client.post("/produtos/", json={
                "nome": f"{self.prefixo} {indice}",
                "descricao": f"Descrição teste {indice}",
                "preco": f"{10 + indice}.00",
                "quantidade": (indice + 1) * 10,
            })
            self.assertEqual(resposta.status_code, 201, resposta.text)
            self.produtos.append(resposta.json())

    def tearDown(self):
        if hasattr(self, "conexao") and not self.conexao.closed:
            self.conexao.execute(
                "DELETE FROM movimentacoes_estoque WHERE produto_nome LIKE %s",
                (f"{self.prefixo}%",),
            )
            self.conexao.execute(
                "DELETE FROM produtos WHERE nome LIKE %s",
                (f"{self.prefixo}%",),
            )
            self.conexao.close()

    def test_postgresql_pagina_e_filtra_produtos(self):
        primeira = self.client.get("/produtos/", params={"busca": self.prefixo, "limite": 2})
        segunda = self.client.get(
            "/produtos/",
            params={"busca": self.prefixo, "limite": 2, "deslocamento": 2},
        )
        filtrada = self.client.get(
            "/produtos/",
            params={"busca": self.prefixo, "estoque_minimo": 20, "preco_minimo": "11.00"},
        )

        self.assertEqual(primeira.status_code, 200, primeira.text)
        self.assertEqual(segunda.status_code, 200, segunda.text)
        self.assertEqual(len(primeira.json()), 2)
        self.assertEqual(len(segunda.json()), 1)
        self.assertEqual(len(filtrada.json()), 2)

    def test_postgresql_pagina_e_filtra_historico(self):
        produto_id = self.produtos[0]["id"]
        for _ in range(3):
            resposta = self.client.post("/movimentacoes/entrada", json={
                "produto_id": produto_id, "quantidade": 1
            })
            self.assertEqual(resposta.status_code, 201, resposta.text)
        resposta = self.client.post("/movimentacoes/saida", json={
            "produto_id": produto_id, "quantidade": 1
        })
        self.assertEqual(resposta.status_code, 201, resposta.text)

        pagina = self.client.get(
            "/movimentacoes/",
            params={
                "produto_id": produto_id,
                "tipo": "entrada",
                "data_inicio": date.today().isoformat(),
                "data_fim": date.today().isoformat(),
                "limite": 2,
            },
        )
        pagina_seguinte = self.client.get(
            f"/movimentacoes/produto/{produto_id}",
            params={"tipo": "entrada", "limite": 2, "deslocamento": 1},
        )
        busca_nome = self.client.get(
            "/movimentacoes/",
            params={"produto_nome": self.prefixo, "limite": 10},
        )

        self.assertEqual(pagina.status_code, 200, pagina.text)
        self.assertEqual(pagina_seguinte.status_code, 200, pagina_seguinte.text)
        self.assertEqual(len(pagina.json()), 2)
        self.assertEqual(len(pagina_seguinte.json()), 2)
        self.assertEqual(len(busca_nome.json()), 4)
        self.assertTrue(all(item["tipo"] == "entrada" for item in pagina.json()))

    def test_postgresql_rejeita_intervalos_invertidos(self):
        resposta_produtos = self.client.get(
            "/produtos/",
            params={"estoque_minimo": 20, "estoque_maximo": 10},
        )
        resposta_movimentacoes = self.client.get(
            "/movimentacoes/",
            params={"data_inicio": "2026-12-02", "data_fim": "2026-12-01"},
        )
        self.assertEqual(resposta_produtos.status_code, 400)
        self.assertEqual(resposta_movimentacoes.status_code, 400)

    def test_postgresql_relatorio_tem_paginacao_filtros_e_totais_globais(self):
        produto_id = self.produtos[0]["id"]
        for _ in range(3):
            resposta = self.client.post("/movimentacoes/entrada", json={
                "produto_id": produto_id, "quantidade": 2
            })
            self.assertEqual(resposta.status_code, 201, resposta.text)
        resposta_saida = self.client.post("/movimentacoes/saida", json={
            "produto_id": produto_id, "quantidade": 1
        })
        self.assertEqual(resposta_saida.status_code, 201, resposta_saida.text)

        parametros = {
            "data_inicio": date.today().isoformat(),
            "data_fim": date.today().isoformat(),
            "produto_id": produto_id,
            "produto_nome": self.prefixo,
            "tipo": "entrada",
            "limite": 2,
        }
        primeira = self.client.get("/relatorios/movimentacoes", params=parametros)
        parametros["deslocamento"] = 2
        segunda = self.client.get("/relatorios/movimentacoes", params=parametros)

        self.assertEqual(primeira.status_code, 200, primeira.text)
        self.assertEqual(segunda.status_code, 200, segunda.text)
        relatorio = primeira.json()
        self.assertEqual(relatorio["quantidade_movimentacoes"], 3)
        self.assertEqual(relatorio["total_entradas"], 6)
        self.assertEqual(relatorio["total_saidas"], 0)
        self.assertEqual(len(relatorio["movimentacoes"]), 2)
        self.assertEqual(len(segunda.json()["movimentacoes"]), 1)
        self.assertTrue(all(item["tipo"] == "entrada" for item in relatorio["movimentacoes"]))

    def test_postgresql_resumo_calcula_valor_e_saldo_liquido(self):
        produto_id = self.produtos[0]["id"]
        entrada = self.client.post("/movimentacoes/entrada", json={
            "produto_id": produto_id, "quantidade": 5
        })
        saida = self.client.post("/movimentacoes/saida", json={
            "produto_id": produto_id, "quantidade": 2
        })
        self.assertEqual(entrada.status_code, 201, entrada.text)
        self.assertEqual(saida.status_code, 201, saida.text)

        resposta = self.client.get("/relatorios/resumo", params={
            "data_inicio": date.today().isoformat(),
            "data_fim": date.today().isoformat(),
        })
        self.assertEqual(resposta.status_code, 200, resposta.text)
        resumo = resposta.json()
        self.assertEqual(resumo["total_entradas"], 5)
        self.assertEqual(resumo["total_saidas"], 2)
        self.assertEqual(resumo["saldo_liquido_movimentacoes"], 3)
        self.assertEqual(resumo["quantidade_movimentacoes_periodo"], 2)
        self.assertGreaterEqual(float(resumo["valor_total_em_estoque"]), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
