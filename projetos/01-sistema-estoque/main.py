# ==================================================
# 1. IMPORTAÇÕES
# ==================================================
# FastAPI monta a API e centraliza o tratamento de erros.
# Os handlers abaixo evitam respostas técnicas ou inconsistentes.

import logging

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from routers.produtos import router as router_produtos
from routers.movimentacoes import router as router_movimentacoes
from routers.relatorios import router as router_relatorios


# ==================================================
# 2. LOG E FORMATO PADRÃO DE ERRO
# ==================================================

logger = logging.getLogger("sistema_estoque")


def resposta_erro(status_code: int, codigo: str, mensagem: str, campos=None, headers=None):
    """Monta todas as respostas de erro no mesmo formato JSON."""
    erro = {
        "codigo": codigo,
        "mensagem": mensagem,
    }
    if campos:
        erro["campos"] = campos

    return JSONResponse(
        status_code=status_code,
        content={"erro": erro},
        headers=headers,
    )


# ==================================================
# 3. CONFIGURAÇÃO DA APLICAÇÃO
# ==================================================

app = FastAPI(
    title="Sistema de Controle de Estoque",
    description="API para gerenciamento de produtos e movimentações de estoque",
    version="1.0.0",
)


# ==================================================
# 4. TRATAMENTO CENTRALIZADO DE ERROS HTTP
# ==================================================
# Mantém os códigos HTTP e mensagens úteis, mas padroniza o JSON.

@app.exception_handler(HTTPException)
async def tratar_erro_http(request: Request, exc: HTTPException):
    mensagens_padrao = {
        400: ("requisicao_invalida", "A solicitação contém dados inválidos."),
        404: ("recurso_nao_encontrado", "O recurso solicitado não foi encontrado."),
        409: ("conflito", "A operação não pode ser concluída devido a um conflito."),
        422: ("requisicao_invalida", "Os dados enviados são inválidos."),
    }

    codigo, mensagem_padrao = mensagens_padrao.get(
        exc.status_code,
        ("erro_http", "Não foi possível concluir a solicitação."),
    )

    # Mensagens de negócio escritas pela própria API podem ser exibidas.
    mensagem = exc.detail if isinstance(exc.detail, str) else mensagem_padrao

    return resposta_erro(
        exc.status_code,
        codigo,
        mensagem,
        headers=exc.headers,
    )


# ==================================================
# 5. TRATAMENTO DE ENTRADAS INVÁLIDAS
# ==================================================
# Retorna o campo e o motivo, sem devolver o valor recebido,
# dados internos ou detalhes da implementação do Pydantic.

@app.exception_handler(RequestValidationError)
async def tratar_entrada_invalida(request: Request, exc: RequestValidationError):
    campos = []

    for erro in exc.errors():
        localizacao = ".".join(str(parte) for parte in erro.get("loc", []))
        campos.append({
            "campo": localizacao,
            "mensagem": erro.get("msg", "Valor inválido."),
        })

    return resposta_erro(
        422,
        "requisicao_invalida",
        "Os dados enviados são inválidos. Confira os campos informados.",
        campos,
    )


# ==================================================
# 6. TRATAMENTO DE FALHAS DO POSTGRESQL
# ==================================================
# Erros de conexão recebem HTTP 503. Outros erros do banco
# recebem HTTP 500. Detalhes técnicos ficam somente nos logs.

@app.exception_handler(psycopg.OperationalError)
async def tratar_falha_conexao(request: Request, exc: psycopg.OperationalError):
    logger.error("Falha de conexão ou operação com o PostgreSQL. Tipo: %s", type(exc).__name__)
    return resposta_erro(
        503,
        "banco_indisponivel",
        "O banco de dados está indisponível no momento. Tente novamente mais tarde.",
    )


@app.exception_handler(psycopg.Error)
async def tratar_erro_postgresql(request: Request, exc: psycopg.Error):
    logger.error("Erro interno durante uma operação no PostgreSQL. Tipo: %s", type(exc).__name__)
    return resposta_erro(
        500,
        "erro_banco_dados",
        "Não foi possível concluir a operação no banco de dados.",
    )


# ==================================================
# 7. TRATAMENTO DE ERROS INESPERADOS
# ==================================================
# Impede que exceções e rastreamentos internos sejam enviados ao cliente.

@app.exception_handler(Exception)
async def tratar_erro_interno(request: Request, exc: Exception):
    logger.error("Erro interno não tratado pela aplicação. Tipo: %s", type(exc).__name__)
    return resposta_erro(
        500,
        "erro_interno",
        "Ocorreu um erro interno. Tente novamente mais tarde.",
    )


# ==================================================
# 8. REGISTRO DAS ROTAS
# ==================================================

app.include_router(router_produtos)
app.include_router(router_movimentacoes)
app.include_router(router_relatorios)


# ==================================================
# 9. ROTA INICIAL
# ==================================================

@app.get("/")
def inicio():
    return {
        "mensagem": "Sistema de Controle de Estoque funcionando!"
    }
