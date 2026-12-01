# ==================================================
# 1. IMPORTAÇÕES
# ==================================================

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


# ==================================================
# 2. PRODUTOS COM ESTOQUE BAIXO
# ==================================================

class ProdutoEstoqueBaixo(BaseModel):
    id: int
    nome: str
    quantidade: int
    preco: Decimal


# ==================================================
# 3. RELATÓRIO DE MOVIMENTAÇÕES POR PERÍODO
# ==================================================

class MovimentacaoRelatorioItem(BaseModel):
    id: int
    produto_id: int | None
    produto_nome: str
    tipo: str
    quantidade: int
    data_hora: datetime
    estoque_apos_movimentacao: int | None


class MovimentacaoRelatorio(BaseModel):
    data_inicio: date
    data_fim: date
    total_entradas: int
    total_saidas: int
    quantidade_movimentacoes: int
    limite: int
    deslocamento: int
    movimentacoes: list[MovimentacaoRelatorioItem]


# ==================================================
# 4. RESUMO GERAL DO ESTOQUE
# ==================================================

class ResumoEstoque(BaseModel):
    total_produtos_cadastrados: int
    total_unidades_em_estoque: int
    produtos_com_estoque_baixo: int
    limite_estoque_baixo: int
    valor_total_em_estoque: Decimal
    data_inicio: date
    data_fim: date
    total_entradas: int
    total_saidas: int
    saldo_liquido_movimentacoes: int
    quantidade_movimentacoes_periodo: int
