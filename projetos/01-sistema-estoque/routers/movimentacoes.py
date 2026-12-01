# ==================================================
# 1. IMPORTAÇÕES
# ==================================================

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from database import conectar_banco
from schemas.movimentacao import MovimentacaoCreate, MovimentacaoResponse
from security import exigir_admin


# ==================================================
# 2. CONFIGURAÇÃO DAS ROTAS
# ==================================================

router = APIRouter(prefix="/movimentacoes", tags=["Movimentações"])


# ==================================================
# 3. REGISTRO DE ENTRADA
# ==================================================
# Atualização do estoque e histórico ocorrem na mesma transação.

@router.post("/entrada", response_model=MovimentacaoResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(exigir_admin)])
def registrar_entrada(movimentacao: MovimentacaoCreate):
    with conectar_banco() as conexao:
        with conexao.cursor() as cursor:
            cursor.execute(
                """
                UPDATE produtos
                SET quantidade = quantidade + %s
                WHERE id = %s
                RETURNING id, nome, quantidade;
                """,
                (movimentacao.quantidade, movimentacao.produto_id)
            )
            produto = cursor.fetchone()

            if produto is None:
                raise HTTPException(status_code=404, detail="Produto não encontrado.")

            cursor.execute(
                """
                INSERT INTO movimentacoes_estoque
                    (produto_id, produto_nome, tipo, quantidade, estoque_apos_movimentacao)
                VALUES (%s, %s, 'entrada', %s, %s)
                RETURNING id, produto_id, produto_nome, tipo, quantidade,
                          data_hora, estoque_apos_movimentacao;
                """,
                (produto[0], produto[1], movimentacao.quantidade, produto[2])
            )
            registro = cursor.fetchone()

    return MovimentacaoResponse(
        id=registro[0], produto_id=registro[1], produto_nome=registro[2],
        tipo=registro[3], quantidade=registro[4], data_hora=registro[5],
        estoque_apos_movimentacao=registro[6]
    )


# ==================================================
# 4. REGISTRO DE SAÍDA
# ==================================================

@router.post("/saida", response_model=MovimentacaoResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(exigir_admin)])
def registrar_saida(movimentacao: MovimentacaoCreate):
    with conectar_banco() as conexao:
        with conexao.cursor() as cursor:
            cursor.execute(
                """
                UPDATE produtos
                SET quantidade = quantidade - %s
                WHERE id = %s AND quantidade >= %s
                RETURNING id, nome, quantidade;
                """,
                (movimentacao.quantidade, movimentacao.produto_id, movimentacao.quantidade)
            )
            produto = cursor.fetchone()

            if produto is None:
                cursor.execute("SELECT quantidade FROM produtos WHERE id = %s;", (movimentacao.produto_id,))
                estoque = cursor.fetchone()

                if estoque is None:
                    raise HTTPException(status_code=404, detail="Produto não encontrado.")

                raise HTTPException(
                    status_code=409,
                    detail=f"Estoque insuficiente. Quantidade disponível: {estoque[0]}."
                )

            cursor.execute(
                """
                INSERT INTO movimentacoes_estoque
                    (produto_id, produto_nome, tipo, quantidade, estoque_apos_movimentacao)
                VALUES (%s, %s, 'saida', %s, %s)
                RETURNING id, produto_id, produto_nome, tipo, quantidade,
                          data_hora, estoque_apos_movimentacao;
                """,
                (produto[0], produto[1], movimentacao.quantidade, produto[2])
            )
            registro = cursor.fetchone()

    return MovimentacaoResponse(
        id=registro[0], produto_id=registro[1], produto_nome=registro[2],
        tipo=registro[3], quantidade=registro[4], data_hora=registro[5],
        estoque_apos_movimentacao=registro[6]
    )


# ==================================================
# 5. CONSULTA DO HISTÓRICO COM PAGINAÇÃO E FILTROS
# ==================================================
# A consulta global aceita filtros combináveis por produto, tipo,
# nome do produto e período. Nunca devolve mais de 100 registros.

@router.get("/", response_model=list[MovimentacaoResponse])
def listar_movimentacoes(
    limite: int = Query(default=20, ge=1, le=100),
    deslocamento: int = Query(default=0, ge=0),
    produto_id: int | None = Query(default=None, gt=0),
    tipo: Literal["entrada", "saida"] | None = None,
    produto_nome: str | None = Query(default=None, min_length=1, max_length=150),
    data_inicio: date | None = None,
    data_fim: date | None = None,
):
    if data_inicio is not None and data_fim is not None and data_inicio > data_fim:
        raise HTTPException(status_code=400, detail="Data inicial não pode ser posterior à data final.")

    if produto_nome is not None and not produto_nome.strip():
        raise HTTPException(status_code=400, detail="O nome do produto não pode conter apenas espaços.")

    nome = produto_nome.strip() if produto_nome else None
    padrao = f"%{nome}%" if nome else None

    with conectar_banco() as conexao:
        with conexao.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, produto_id, produto_nome, tipo, quantidade,
                       data_hora, estoque_apos_movimentacao
                FROM movimentacoes_estoque
                WHERE (%s::integer IS NULL OR produto_id = %s)
                  AND (%s::text IS NULL OR tipo = %s)
                  AND (%s::text IS NULL OR produto_nome ILIKE %s)
                  AND (%s::date IS NULL OR data_hora >= %s)
                  AND (%s::date IS NULL OR data_hora < (%s::date + INTERVAL '1 day'))
                ORDER BY data_hora DESC, id DESC
                LIMIT %s OFFSET %s;
                """,
                (
                    produto_id, produto_id,
                    tipo, tipo,
                    nome, padrao,
                    data_inicio, data_inicio,
                    data_fim, data_fim,
                    limite, deslocamento
                )
            )
            registros = cursor.fetchall()

    return [
        MovimentacaoResponse(
            id=registro[0], produto_id=registro[1], produto_nome=registro[2],
            tipo=registro[3], quantidade=registro[4], data_hora=registro[5],
            estoque_apos_movimentacao=registro[6]
        )
        for registro in registros
    ]


# ==================================================
# 6. HISTÓRICO DE UM PRODUTO COM PAGINAÇÃO
# ==================================================

@router.get("/produto/{produto_id}", response_model=list[MovimentacaoResponse])
def listar_movimentacoes_produto(
    produto_id: int = Path(gt=0),
    limite: int = Query(default=20, ge=1, le=100),
    deslocamento: int = Query(default=0, ge=0),
    tipo: Literal["entrada", "saida"] | None = None,
    data_inicio: date | None = None,
    data_fim: date | None = None,
):
    if data_inicio is not None and data_fim is not None and data_inicio > data_fim:
        raise HTTPException(status_code=400, detail="Data inicial não pode ser posterior à data final.")

    with conectar_banco() as conexao:
        with conexao.cursor() as cursor:
            cursor.execute("SELECT id FROM produtos WHERE id = %s;", (produto_id,))
            if cursor.fetchone() is None:
                raise HTTPException(status_code=404, detail="Produto não encontrado.")

            cursor.execute(
                """
                SELECT id, produto_id, produto_nome, tipo, quantidade,
                       data_hora, estoque_apos_movimentacao
                FROM movimentacoes_estoque
                WHERE produto_id = %s
                  AND (%s::text IS NULL OR tipo = %s)
                  AND (%s::date IS NULL OR data_hora >= %s)
                  AND (%s::date IS NULL OR data_hora < (%s::date + INTERVAL '1 day'))
                ORDER BY data_hora DESC, id DESC
                LIMIT %s OFFSET %s;
                """,
                (
                    produto_id, tipo, tipo,
                    data_inicio, data_inicio,
                    data_fim, data_fim,
                    limite, deslocamento
                )
            )
            registros = cursor.fetchall()

    return [
        MovimentacaoResponse(
            id=registro[0], produto_id=registro[1], produto_nome=registro[2],
            tipo=registro[3], quantidade=registro[4], data_hora=registro[5],
            estoque_apos_movimentacao=registro[6]
        )
        for registro in registros
    ]
