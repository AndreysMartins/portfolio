"""Testes isolados das operações de produtos e movimentações.

O banco em memória abaixo simula somente as consultas usadas pelas rotas.
Nenhuma conexão com o PostgreSQL real é aberta durante estes testes.
"""
import os
import re
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import patch

from fastapi.testclient import TestClient

from main import app


def normalizar(valor):
    return re.sub(r"\s+", " ", (valor or "").strip().lower())


class BancoEmMemoria:
    def __init__(self):
        self.produtos = {}
        self.movimentacoes = []
        self.proximo_produto = 1
        self.proxima_movimentacao = 1

    def __enter__(self):
        return self

    def __exit__(self, tipo, valor, traceback):
        return False

    def cursor(self):
        return CursorEmMemoria(self)


class CursorEmMemoria:
    def __init__(self, banco):
        self.banco = banco
        self.resultado = None
        self.resultados = []

    def __enter__(self):
        return self

    def __exit__(self, tipo, valor, traceback):
        return False

    def fetchone(self):
        return self.resultado

    def fetchall(self):
        return self.resultados

    def executar_movimentacao(self, produto_id, tipo, quantidade):
        produto = self.banco.produtos.get(produto_id)
        if produto is None or (tipo == "saida" and produto["quantidade"] < quantidade):
            return None
        produto["quantidade"] += quantidade if tipo == "entrada" else -quantidade
        registro = (
            self.banco.proxima_movimentacao, produto_id, produto["nome"], tipo,
            quantidade, datetime.now(timezone.utc), produto["quantidade"]
        )
        self.banco.proxima_movimentacao += 1
        self.banco.movimentacoes.append(registro)
        return registro

    def execute(self, consulta, parametros=None):
        sql = " ".join(consulta.lower().split())
        p = parametros or ()
        self.resultado = None
        self.resultados = []

        if sql.startswith("select id from produtos where regexp_replace"):
            nome, descricao, preco, *resto = p
            excluir_id = resto[0] if resto else None
            for produto in self.banco.produtos.values():
                if (
                    normalizar(produto["nome"]) == normalizar(nome)
                    and normalizar(produto["descricao"]) == normalizar(descricao)
                    and produto["preco"] == Decimal(str(preco))
                    and produto["id"] != excluir_id
                ):
                    self.resultado = (produto["id"],)
                    break

        elif sql.startswith("insert into produtos"):
            nome, descricao, preco, quantidade = p
            produto_id = self.banco.proximo_produto
            self.banco.proximo_produto += 1
            produto = {
                "id": produto_id, "nome": nome, "descricao": descricao,
                "preco": Decimal(str(preco)), "quantidade": quantidade
            }
            self.banco.produtos[produto_id] = produto
            self.resultado = tuple(produto[k] for k in ("id", "nome", "descricao", "preco", "quantidade"))

        elif sql.startswith("select id, nome, descricao, preco, quantidade from produtos where id"):
            produto = self.banco.produtos.get(p[0])
            if produto:
                self.resultado = tuple(produto[k] for k in ("id", "nome", "descricao", "preco", "quantidade"))

        elif sql.startswith("select id, nome, descricao, preco, quantidade from produtos where (%s::text is null"):
            termo, _, _, estoque_min, _, estoque_max, _, preco_min, _, preco_max, _, limite, deslocamento = p
            produtos = sorted(self.banco.produtos.values(), key=lambda item: item["id"])

            if termo:
                termo = termo.lower()
                produtos = [
                    item for item in produtos
                    if termo in item["nome"].lower()
                    or termo in (item["descricao"] or "").lower()
                ]
            if estoque_min is not None:
                produtos = [item for item in produtos if item["quantidade"] >= estoque_min]
            if estoque_max is not None:
                produtos = [item for item in produtos if item["quantidade"] <= estoque_max]
            if preco_min is not None:
                produtos = [item for item in produtos if item["preco"] >= Decimal(str(preco_min))]
            if preco_max is not None:
                produtos = [item for item in produtos if item["preco"] <= Decimal(str(preco_max))]

            produtos = produtos[deslocamento:deslocamento + limite]
            self.resultados = [
                tuple(produto[k] for k in ("id", "nome", "descricao", "preco", "quantidade"))
                for produto in produtos
            ]

        elif sql.startswith("select id, nome, descricao, preco, quantidade from produtos order by"):
            self.resultados = [
                tuple(produto[k] for k in ("id", "nome", "descricao", "preco", "quantidade"))
                for produto in sorted(self.banco.produtos.values(), key=lambda item: item["id"])
            ]

        elif sql.startswith("select id from produtos where id"):
            if p[0] in self.banco.produtos:
                self.resultado = (p[0],)

        elif sql.startswith("update produtos set nome"):
            nome, descricao, preco, produto_id = p
            produto = self.banco.produtos.get(produto_id)
            if produto:
                produto.update(nome=nome, descricao=descricao, preco=Decimal(str(preco)))
                self.resultado = tuple(produto[k] for k in ("id", "nome", "descricao", "preco", "quantidade"))

        elif sql.startswith("delete from produtos"):
            produto = self.banco.produtos.pop(p[0], None)
            if produto:
                self.resultado = (produto["id"],)

        elif sql.startswith("update produtos set quantidade = quantidade +"):
            quantidade, produto_id = p
            self.resultado = self.executar_movimentacao(produto_id, "entrada", quantidade)

        elif sql.startswith("update produtos set quantidade = quantidade -"):
            quantidade, produto_id, _ = p
            self.resultado = self.executar_movimentacao(produto_id, "saida", quantidade)

        elif sql.startswith("select quantidade from produtos where id"):
            produto = self.banco.produtos.get(p[0])
            if produto:
                self.resultado = (produto["quantidade"],)

        elif sql.startswith("insert into movimentacoes_estoque"):
            # A movimentação já foi registrada junto da atualização do estoque.
            self.resultado = self.banco.movimentacoes[-1]

        elif sql.startswith("select id, produto_id, produto_nome, tipo, quantidade"):
            movimentacoes = list(self.banco.movimentacoes)

            nome = None
            if "where produto_id = %s and" in sql:
                produto_id, tipo, _, data_inicio, _, data_fim, _, limite, deslocamento = p
                movimentacoes = [item for item in movimentacoes if item[1] == produto_id]
            else:
                produto_id, _, tipo, _, nome, _, data_inicio, _, data_fim, _, limite, deslocamento = p
                if produto_id is not None:
                    movimentacoes = [item for item in movimentacoes if item[1] == produto_id]

            if tipo is not None:
                movimentacoes = [item for item in movimentacoes if item[3] == tipo]
            if nome:
                termo = nome.lower()
                movimentacoes = [item for item in movimentacoes if termo in item[2].lower()]
            if data_inicio is not None:
                movimentacoes = [item for item in movimentacoes if item[5].date() >= data_inicio]
            if data_fim is not None:
                movimentacoes = [item for item in movimentacoes if item[5].date() <= data_fim]

            movimentacoes.sort(key=lambda item: (item[5], item[0]), reverse=True)
            self.resultados = movimentacoes[deslocamento:deslocamento + limite]

        else:
            raise AssertionError(f"Consulta SQL não simulada no teste: {sql}")


class TestOperacoes(unittest.TestCase):
    def setUp(self):
        self.auth_env = patch.dict(os.environ, {"API_ADMIN_TOKEN": "chave-de-teste-com-mais-de-trinta-e-dois-caracteres"})
        self.auth_env.start()
        self.addCleanup(self.auth_env.stop)
        self.banco = BancoEmMemoria()
        self.patcher_produtos = patch("routers.produtos.conectar_banco", self.conectar)
        self.patcher_movimentacoes = patch("routers.movimentacoes.conectar_banco", self.conectar)
        self.patcher_produtos.start()
        self.patcher_movimentacoes.start()
        self.addCleanup(self.patcher_produtos.stop)
        self.addCleanup(self.patcher_movimentacoes.stop)
        self.client = TestClient(
            app,
            headers={"Authorization": "Bearer chave-de-teste-com-mais-de-trinta-e-dois-caracteres"},
        )

    def conectar(self):
        return self.banco

    def cadastrar(self, nome="Café", descricao="Pacote 500g", preco="18.90", quantidade=10):
        return self.client.post("/produtos/", json={
            "nome": nome, "descricao": descricao,
            "preco": preco, "quantidade": quantidade
        })

    def test_cadastrar_produto(self):
        resposta = self.cadastrar()
        self.assertEqual(resposta.status_code, 201)
        self.assertEqual(resposta.json()["nome"], "Café")
        self.assertEqual(resposta.json()["quantidade"], 10)

    def test_consultar_produto(self):
        produto = self.cadastrar().json()
        resposta = self.client.get(f"/produtos/{produto['id']}")
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["id"], produto["id"])

    def test_listar_produtos(self):
        self.cadastrar()
        self.cadastrar("Chá", "Caixa 20 sachês", "12.00", 5)
        resposta = self.client.get("/produtos/")
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.json()), 2)

    def test_atualizar_produto_sem_alterar_estoque(self):
        produto = self.cadastrar().json()
        resposta = self.client.put(f"/produtos/{produto['id']}", json={
            "nome": "Café especial", "descricao": "Pacote 500g", "preco": "22.50"
        })
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["nome"], "Café especial")
        self.assertEqual(resposta.json()["quantidade"], 10)

    def test_excluir_produto(self):
        produto = self.cadastrar().json()
        resposta = self.client.delete(f"/produtos/{produto['id']}")
        self.assertEqual(resposta.status_code, 204)
        self.assertNotIn(produto["id"], self.banco.produtos)

    def test_registrar_entrada(self):
        produto = self.cadastrar().json()
        resposta = self.client.post("/movimentacoes/entrada", json={
            "produto_id": produto["id"], "quantidade": 4
        })
        self.assertEqual(resposta.status_code, 201)
        self.assertEqual(resposta.json()["tipo"], "entrada")
        self.assertEqual(resposta.json()["estoque_apos_movimentacao"], 14)

    def test_registrar_saida(self):
        produto = self.cadastrar().json()
        resposta = self.client.post("/movimentacoes/saida", json={
            "produto_id": produto["id"], "quantidade": 3
        })
        self.assertEqual(resposta.status_code, 201)
        self.assertEqual(resposta.json()["tipo"], "saida")
        self.assertEqual(resposta.json()["estoque_apos_movimentacao"], 7)

    def test_impedir_saida_com_estoque_insuficiente(self):
        produto = self.cadastrar(quantidade=2).json()
        resposta = self.client.post("/movimentacoes/saida", json={
            "produto_id": produto["id"], "quantidade": 3
        })
        self.assertEqual(resposta.status_code, 409)
        self.assertEqual(self.banco.produtos[produto["id"]]["quantidade"], 2)
        self.assertEqual(self.banco.movimentacoes, [])

    def test_impedir_produto_duplicado(self):
        self.cadastrar()
        resposta = self.cadastrar("  CAFÉ ", "Pacote   500g", "18.90", 99)
        self.assertEqual(resposta.status_code, 409)

    def test_consultar_id_inexistente(self):
        resposta = self.client.get("/produtos/999")
        self.assertEqual(resposta.status_code, 404)

    def test_atualizar_id_inexistente(self):
        resposta = self.client.put("/produtos/999", json={
            "nome": "Novo", "descricao": "Descrição", "preco": "10.00"
        })
        self.assertEqual(resposta.status_code, 404)

    def test_excluir_id_inexistente(self):
        resposta = self.client.delete("/produtos/999")
        self.assertEqual(resposta.status_code, 404)

    def test_movimentar_produto_inexistente(self):
        resposta = self.client.post("/movimentacoes/entrada", json={
            "produto_id": 999, "quantidade": 1
        })
        self.assertEqual(resposta.status_code, 404)

    def test_paginacao_de_produtos_respeita_limite_e_deslocamento(self):
        self.cadastrar()
        self.cadastrar("Chá", "Caixa 20 sachês", "12.00", 5)
        self.cadastrar("Arroz", "Pacote 1kg", "8.00", 20)

        primeira_pagina = self.client.get("/produtos/?limite=2&deslocamento=0")
        segunda_pagina = self.client.get("/produtos/?limite=2&deslocamento=2")

        self.assertEqual(primeira_pagina.status_code, 200)
        self.assertEqual(len(primeira_pagina.json()), 2)
        self.assertEqual(len(segunda_pagina.json()), 1)
        self.assertNotEqual(primeira_pagina.json()[0]["id"], segunda_pagina.json()[0]["id"])

    def test_filtros_de_produtos_por_texto_estoque_e_preco(self):
        self.cadastrar("Café especial", "Pacote 500g", "18.90", 10)
        self.cadastrar("Café tradicional", "Pacote 250g", "12.00", 3)
        self.cadastrar("Chá verde", "Caixa 20 sachês", "9.00", 15)

        resposta = self.client.get(
            "/produtos/",
            params={"busca": "café", "estoque_minimo": 5, "preco_minimo": "15.00"},
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.json()), 1)
        self.assertEqual(resposta.json()[0]["nome"], "Café especial")

    def test_paginacao_rejeita_limite_acima_de_100(self):
        resposta = self.client.get("/produtos/?limite=101")
        self.assertEqual(resposta.status_code, 422)

    def test_historico_geral_pagina_e_filtra_por_tipo(self):
        produto = self.cadastrar().json()
        for _ in range(3):
            self.client.post("/movimentacoes/entrada", json={
                "produto_id": produto["id"], "quantidade": 1
            })
        self.client.post("/movimentacoes/saida", json={
            "produto_id": produto["id"], "quantidade": 1
        })

        resposta = self.client.get(
            "/movimentacoes/",
            params={"tipo": "entrada", "limite": 2, "deslocamento": 1},
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.json()), 2)
        self.assertTrue(all(item["tipo"] == "entrada" for item in resposta.json()))

    def test_historico_de_produto_tambem_tem_paginacao(self):
        produto = self.cadastrar().json()
        for _ in range(3):
            self.client.post("/movimentacoes/entrada", json={
                "produto_id": produto["id"], "quantidade": 1
            })

        resposta = self.client.get(
            f"/movimentacoes/produto/{produto['id']}?limite=2&deslocamento=1"
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.json()), 2)


if __name__ == "__main__":
    unittest.main()
