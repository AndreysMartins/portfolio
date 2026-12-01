# ==================================================
# 1. IMPORTAÇÕES
# ==================================================
# Query valida os filtros e limites recebidos pela URL.
# Decimal mantém a precisão dos filtros de preço.

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from psycopg.errors import UniqueViolation

from database import conectar_banco
from schemas.produto import ProdutoCreate, ProdutoResponse, ProdutoUpdate
from security import exigir_admin


# ==================================================
# 2. CONFIGURAÇÃO DAS ROTAS DE PRODUTOS
# ==================================================

router = APIRouter(prefix="/produtos", tags=["Produtos"])


# ==================================================
# 3. VERIFICAÇÃO DE PRODUTO DUPLICADO
# ==================================================
# Considera nome, descrição e preço. Caixa e espaços extras
# não alteram a identidade do produto.

def produto_duplicado(cursor, produto: ProdutoCreate, produto_id: int | None = None):
    consulta = """
        SELECT id
        FROM produtos
        WHERE regexp_replace(lower(btrim(nome)), '\\s+', ' ', 'g') =
              regexp_replace(lower(btrim(%s)), '\\s+', ' ', 'g')
          AND regexp_replace(lower(btrim(coalesce(descricao, ''))), '\\s+', ' ', 'g') =
              regexp_replace(lower(btrim(coalesce(%s, ''))), '\\s+', ' ', 'g')
          AND preco = %s
    """

    parametros = [produto.nome, produto.descricao, produto.preco]

    if produto_id is not None:
        consulta += " AND id <> %s"
        parametros.append(produto_id)

    cursor.execute(consulta + " LIMIT 1;", parametros)
    return cursor.fetchone() is not None


# ==================================================
# 4. CADASTRO DE PRODUTO
# ==================================================

@router.post("/", response_model=ProdutoResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(exigir_admin)])
def cadastrar_produto(produto: ProdutoCreate):
    try:
        with conectar_banco() as conexao:
            with conexao.cursor() as cursor:
                if produto_duplicado(cursor, produto):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Já existe um produto com o mesmo nome, descrição e preço."
                    )

                cursor.execute(
                    """
                    INSERT INTO produtos (nome, descricao, preco, quantidade)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id, nome, descricao, preco, quantidade;
                    """,
                    (produto.nome, produto.descricao, produto.preco, produto.quantidade)
                )
                registro = cursor.fetchone()

    except UniqueViolation:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe um produto com o mesmo nome, descrição e preço."
        )

    return ProdutoResponse(
        id=registro[0], nome=registro[1], descricao=registro[2],
        preco=registro[3], quantidade=registro[4]
    )


# ==================================================
# 5. LISTAGEM DE PRODUTOS COM PAGINAÇÃO E FILTROS
# ==================================================
# A API devolve no máximo 100 produtos por chamada.
# A busca procura parte do nome ou da descrição.
# Os filtros de estoque e preço podem ser combinados.

@router.get("/", response_model=list[ProdutoResponse])
def listar_produtos(
    limite: int = Query(default=20, ge=1, le=100),
    deslocamento: int = Query(default=0, ge=0),
    busca: str | None = Query(default=None, min_length=1, max_length=150),
    estoque_minimo: int | None = Query(default=None, ge=0),
    estoque_maximo: int | None = Query(default=None, ge=0),
    preco_minimo: Decimal | None = Query(default=None, gt=0),
    preco_maximo: Decimal | None = Query(default=None, gt=0),
):
    if estoque_minimo is not None and estoque_maximo is not None and estoque_minimo > estoque_maximo:
        raise HTTPException(status_code=400, detail="Estoque mínimo não pode ser maior que o máximo.")

    if preco_minimo is not None and preco_maximo is not None and preco_minimo > preco_maximo:
        raise HTTPException(status_code=400, detail="Preço mínimo não pode ser maior que o máximo.")

    if busca is not None and not busca.strip():
        raise HTTPException(status_code=400, detail="O termo de busca não pode conter apenas espaços.")

    termo = busca.strip() if busca else None
    padrao = f"%{termo}%" if termo else None

    with conectar_banco() as conexao:
        with conexao.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, nome, descricao, preco, quantidade
                FROM produtos
                WHERE (%s::text IS NULL OR nome ILIKE %s OR COALESCE(descricao, '') ILIKE %s)
                  AND (%s::integer IS NULL OR quantidade >= %s)
                  AND (%s::integer IS NULL OR quantidade <= %s)
                  AND (%s::numeric IS NULL OR preco >= %s)
                  AND (%s::numeric IS NULL OR preco <= %s)
                ORDER BY id
                LIMIT %s OFFSET %s;
                """,
                (
                    termo, padrao, padrao,
                    estoque_minimo, estoque_minimo,
                    estoque_maximo, estoque_maximo,
                    preco_minimo, preco_minimo,
                    preco_maximo, preco_maximo,
                    limite, deslocamento
                )
            )
            registros = cursor.fetchall()

    return [
        ProdutoResponse(
            id=registro[0], nome=registro[1], descricao=registro[2],
            preco=registro[3], quantidade=registro[4]
        )
        for registro in registros
    ]


# ==================================================
# 6. CONSULTA DE UM PRODUTO PELO ID
# ==================================================

@router.get("/{produto_id}", response_model=ProdutoResponse)
def consultar_produto(produto_id: int = Path(gt=0)):
    with conectar_banco() as conexao:
        with conexao.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, nome, descricao, preco, quantidade
                FROM produtos
                WHERE id = %s;
                """,
                (produto_id,)
            )
            registro = cursor.fetchone()

    if registro is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")

    return ProdutoResponse(
        id=registro[0], nome=registro[1], descricao=registro[2],
        preco=registro[3], quantidade=registro[4]
    )


# ==================================================
# 7. ATUALIZAÇÃO COMPLETA DOS DADOS CADASTRAIS
# ==================================================

@router.put("/{produto_id}", response_model=ProdutoResponse, dependencies=[Depends(exigir_admin)])
def atualizar_produto(produto_id: int = Path(gt=0), produto: ProdutoUpdate = ...):
    try:
        with conectar_banco() as conexao:
            with conexao.cursor() as cursor:
                cursor.execute("SELECT id FROM produtos WHERE id = %s;", (produto_id,))
                if cursor.fetchone() is None:
                    raise HTTPException(status_code=404, detail="Produto não encontrado.")

                if produto_duplicado(cursor, produto, produto_id):
                    raise HTTPException(
                        status_code=409,
                        detail="Já existe outro produto com o mesmo nome, descrição e preço."
                    )

                cursor.execute(
                    """
                    UPDATE produtos
                    SET nome = %s, descricao = %s, preco = %s
                    WHERE id = %s
                    RETURNING id, nome, descricao, preco, quantidade;
                    """,
                    (produto.nome, produto.descricao, produto.preco, produto_id)
                )
                registro = cursor.fetchone()

    except UniqueViolation:
        raise HTTPException(
            status_code=409,
            detail="Já existe outro produto com o mesmo nome, descrição e preço."
        )

    return ProdutoResponse(
        id=registro[0], nome=registro[1], descricao=registro[2],
        preco=registro[3], quantidade=registro[4]
    )


# ==================================================
# 8. EXCLUSÃO DE UM PRODUTO
# ==================================================

@router.delete("/{produto_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(exigir_admin)])
def excluir_produto(produto_id: int = Path(gt=0)):
    with conectar_banco() as conexao:
        with conexao.cursor() as cursor:
            cursor.execute(
                "DELETE FROM produtos WHERE id = %s RETURNING id;",
                (produto_id,)
            )
            registro = cursor.fetchone()

    if registro is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")

    return None
