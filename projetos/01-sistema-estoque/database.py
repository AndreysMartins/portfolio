# ==================================================
# 1. IMPORTAÇÕES
# ==================================================
# os acessa as configurações do ambiente.
# psycopg conecta o Python ao PostgreSQL.

import os

import psycopg
from dotenv import load_dotenv


# ==================================================
# 2. CARREGAMENTO DAS CONFIGURAÇÕES
# ==================================================
# Credenciais ficam no arquivo .env e não no código-fonte.

load_dotenv()


# ==================================================
# 3. CONEXÃO COM O BANCO DE DADOS
# ==================================================
# O tempo limite evita que uma API fique aguardando indefinidamente
# quando o servidor PostgreSQL não responde.

def conectar_banco():
    variaveis_obrigatorias = (
        "DB_HOST",
        "DB_PORT",
        "DB_NAME",
        "DB_USER",
        "DB_PASSWORD",
    )

    ausentes = [
        nome for nome in variaveis_obrigatorias
        if not os.getenv(nome)
    ]

    if ausentes:
        # Não inclui valores de configuração nem credenciais na mensagem.
        raise psycopg.OperationalError(
            "Configuração de conexão com o banco de dados incompleta."
        )

    return psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT"),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        connect_timeout=5,
        application_name="sistema_controle_estoque",
    )
