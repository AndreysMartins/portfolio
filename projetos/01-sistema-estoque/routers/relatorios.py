# ==================================================
# 1. IMPORTAÇÕES
# ==================================================

from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from database import conectar_banco
from schemas.relatorio import (
    ProdutoEstoqueBaixo,
    MovimentacaoRelatorio,
    MovimentacaoRelatorioItem,
    ResumoEstoque,
)


# ==================================================
# 2. CONFIGURAÇÃO DAS ROTAS
# ==================================================

router = APIRouter(prefix="/relatorios", tags=["Relatórios"])


# ==================================================
# 3. VALIDAÇÃO DOS FILTROS
# ==================================================

def validar_periodo(data_inicio: date, data_fim: date):
    if data_inicio > data_fim:
        raise HTTPException(
            status_code=400,
            detail="A data inicial não pode ser posterior à data final."
        )


def validar_nome_produto(produto_nome: str | None) -> str | None:
    if produto_nome is not None and not produto_nome.strip():
        raise HTTPException(
            status_code=400,
            detail="O nome do produto não pode conter apenas espaços."
        )
    return produto_nome.strip() if produto_nome else None


# ==================================================
# 4. PRODUTOS COM ESTOQUE BAIXO
# ==================================================

@router.get("/estoque-baixo", response_model=list[ProdutoEstoqueBaixo])
def listar_estoque_baixo(
    limite: int = Query(default=5, ge=0),
    busca: str | None = Query(default=None, min_length=1, max_length=150),
):
    nome = validar_nome_produto(busca)
    padrao = f"%{nome}%" if nome else None

    with conectar_banco() as conexao:
        with conexao.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, nome, quantidade, preco
                FROM produtos
                WHERE quantidade <= %s
                  AND (%s::text IS NULL OR nome ILIKE %s)
                ORDER BY quantidade ASC, nome ASC, id ASC;
                """,
                (limite, nome, padrao)
            )
            registros = cursor.fetchall()

    return [
        ProdutoEstoqueBaixo(
            id=registro[0],
            nome=registro[1],
            quantidade=registro[2],
            preco=registro[3]
        )
        for registro in registros
    ]


# ==================================================
# 5. MOVIMENTAÇÕES POR PERÍODO
# ==================================================
# Os totais representam todo o resultado filtrado, não apenas
# a página atual. A data final inclui o dia inteiro.

@router.get("/movimentacoes", response_model=MovimentacaoRelatorio)
def relatorio_movimentacoes(
    data_inicio: date,
    data_fim: date,
    limite: int = Query(default=20, ge=1, le=100),
    deslocamento: int = Query(default=0, ge=0),
    tipo: Literal["entrada", "saida"] | None = None,
    produto_id: int | None = Query(default=None, gt=0),
    produto_nome: str | None = Query(default=None, min_length=1, max_length=150),
):
    validar_periodo(data_inicio, data_fim)
    nome = validar_nome_produto(produto_nome)
    padrao = f"%{nome}%" if nome else None
    data_fim_exclusiva = data_fim + timedelta(days=1)

    filtros = (data_inicio, data_fim_exclusiva, tipo, tipo,
               produto_id, produto_id, nome, padrao)

    with conectar_banco() as conexao:
        with conexao.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    COUNT(*),
                    COALESCE(SUM(quantidade) FILTER (WHERE tipo = 'entrada'), 0),
                    COALESCE(SUM(quantidade) FILTER (WHERE tipo = 'saida'), 0)
                FROM movimentacoes_estoque
                WHERE data_hora >= %s AND data_hora < %s
                  AND (%s::text IS NULL OR tipo = %s)
                  AND (%s::integer IS NULL OR produto_id = %s)
                  AND (%s::text IS NULL OR produto_nome ILIKE %s);
                """,
                filtros
            )
            totais = cursor.fetchone()

            cursor.execute(
                """
                SELECT id, produto_id, produto_nome, tipo, quantidade,
                       data_hora, estoque_apos_movimentacao
                FROM movimentacoes_estoque
                WHERE data_hora >= %s AND data_hora < %s
                  AND (%s::text IS NULL OR tipo = %s)
                  AND (%s::integer IS NULL OR produto_id = %s)
                  AND (%s::text IS NULL OR produto_nome ILIKE %s)
                ORDER BY data_hora DESC, id DESC
                LIMIT %s OFFSET %s;
                """,
                (*filtros, limite, deslocamento)
            )
            registros = cursor.fetchall()

    movimentacoes = [
        MovimentacaoRelatorioItem(
            id=registro[0],
            produto_id=registro[1],
            produto_nome=registro[2],
            tipo=registro[3],
            quantidade=registro[4],
            data_hora=registro[5],
            estoque_apos_movimentacao=registro[6]
        )
        for registro in registros
    ]

    return MovimentacaoRelatorio(
        data_inicio=data_inicio,
        data_fim=data_fim,
        total_entradas=totais[1],
        total_saidas=totais[2],
        quantidade_movimentacoes=totais[0],
        limite=limite,
        deslocamento=deslocamento,
        movimentacoes=movimentacoes
    )


# ==================================================
# 6. RESUMO GERAL
# ==================================================
# Indicadores de estoque são atuais. Indicadores de movimentação
# consideram exclusivamente o período solicitado.

@router.get("/resumo", response_model=ResumoEstoque)
def resumo_estoque(
    data_inicio: date,
    data_fim: date,
    limite_estoque_baixo: int = Query(default=5, ge=0)
):
    validar_periodo(data_inicio, data_fim)
    data_fim_exclusiva = data_fim + timedelta(days=1)

    with conectar_banco() as conexao:
        with conexao.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    COUNT(*),
                    COALESCE(SUM(quantidade), 0),
                    COUNT(*) FILTER (WHERE quantidade <= %s),
                    COALESCE(SUM(preco * quantidade), 0)
                FROM produtos;
                """,
                (limite_estoque_baixo,)
            )
            indicadores = cursor.fetchone()

            cursor.execute(
                """
                SELECT
                    COALESCE(SUM(quantidade) FILTER (WHERE tipo = 'entrada'), 0),
                    COALESCE(SUM(quantidade) FILTER (WHERE tipo = 'saida'), 0),
                    COUNT(*)
                FROM movimentacoes_estoque
                WHERE data_hora >= %s AND data_hora < %s;
                """,
                (data_inicio, data_fim_exclusiva)
            )
            totais = cursor.fetchone()

    return ResumoEstoque(
        total_produtos_cadastrados=indicadores[0],
        total_unidades_em_estoque=indicadores[1],
        produtos_com_estoque_baixo=indicadores[2],
        limite_estoque_baixo=limite_estoque_baixo,
        valor_total_em_estoque=indicadores[3],
        data_inicio=data_inicio,
        data_fim=data_fim,
        total_entradas=totais[0],
        total_saidas=totais[1],
        saldo_liquido_movimentacoes=totais[0] - totais[1],
        quantidade_movimentacoes_periodo=totais[2]
    )
