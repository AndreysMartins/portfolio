import unittest
from datetime import date

from fastapi.testclient import TestClient

from main import app


class TestRelatorios(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.data_inicio = "2000-01-01"
        cls.data_fim = "2099-12-31"

    def test_rotas_estao_documentadas(self):
        resposta = self.client.get("/openapi.json")
        self.assertEqual(resposta.status_code, 200)

        caminhos = resposta.json()["paths"]
        self.assertIn("/relatorios/estoque-baixo", caminhos)
        self.assertIn("/relatorios/movimentacoes", caminhos)
        self.assertIn("/relatorios/resumo", caminhos)

    def test_estoque_baixo_respeita_limite(self):
        resposta = self.client.get("/relatorios/estoque-baixo?limite=5")
        self.assertEqual(resposta.status_code, 200)

        produtos = resposta.json()
        for produto in produtos:
            self.assertLessEqual(produto["quantidade"], 5)

    def test_relatorio_de_movimentacoes_confere_totais(self):
        resposta = self.client.get(
            "/relatorios/movimentacoes",
            params={
                "data_inicio": self.data_inicio,
                "data_fim": self.data_fim,
            },
        )
        self.assertEqual(resposta.status_code, 200)

        relatorio = resposta.json()
        movimentacoes = relatorio["movimentacoes"]

        self.assertEqual(
            relatorio["quantidade_movimentacoes"],
            len(movimentacoes),
        )
        self.assertEqual(
            relatorio["total_entradas"],
            sum(item["quantidade"] for item in movimentacoes if item["tipo"] == "entrada"),
        )
        self.assertEqual(
            relatorio["total_saidas"],
            sum(item["quantidade"] for item in movimentacoes if item["tipo"] == "saida"),
        )

    def test_resumo_confere_com_listagens(self):
        produtos = self.client.get("/produtos/").json()
        estoque_baixo = self.client.get(
            "/relatorios/estoque-baixo",
            params={"limite": 5},
        ).json()
        movimentacoes = self.client.get(
            "/relatorios/movimentacoes",
            params={
                "data_inicio": self.data_inicio,
                "data_fim": self.data_fim,
            },
        ).json()

        resposta = self.client.get(
            "/relatorios/resumo",
            params={
                "data_inicio": self.data_inicio,
                "data_fim": self.data_fim,
                "limite_estoque_baixo": 5,
            },
        )
        self.assertEqual(resposta.status_code, 200)

        resumo = resposta.json()
        self.assertEqual(resumo["total_produtos_cadastrados"], len(produtos))
        self.assertEqual(
            resumo["total_unidades_em_estoque"],
            sum(produto["quantidade"] for produto in produtos),
        )
        self.assertEqual(
            resumo["produtos_com_estoque_baixo"],
            len(estoque_baixo),
        )
        self.assertEqual(resumo["total_entradas"], movimentacoes["total_entradas"])
        self.assertEqual(resumo["total_saidas"], movimentacoes["total_saidas"])

    def test_periodo_invertido_e_rejeitado(self):
        resposta = self.client.get(
            "/relatorios/movimentacoes",
            params={
                "data_inicio": "2026-12-02",
                "data_fim": "2026-12-01",
            },
        )
        self.assertEqual(resposta.status_code, 400)

    def test_limite_negativo_e_rejeitado(self):
        resposta = self.client.get("/relatorios/estoque-baixo?limite=-1")
        self.assertEqual(resposta.status_code, 422)


if __name__ == "__main__":
    unittest.main()
