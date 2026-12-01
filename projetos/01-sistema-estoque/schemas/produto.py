# ==================================================
# 1. IMPORTAÇÕES
# ==================================================

from decimal import Decimal

from pydantic import BaseModel, Field, field_validator


# ==================================================
# 2. VALIDAÇÃO COMPARTILHADA DE TEXTO
# ==================================================

def validar_nome(valor: str) -> str:
    nome = valor.strip()
    if not nome:
        raise ValueError("O nome do produto não pode ficar vazio.")
    return nome


def normalizar_descricao(valor: str | None) -> str | None:
    if valor is None:
        return None

    descricao = valor.strip()
    return descricao or None


# ==================================================
# 3. DADOS PARA CADASTRAR UM PRODUTO
# ==================================================

class ProdutoCreate(BaseModel):
    nome: str = Field(min_length=1, max_length=150)
    descricao: str | None = Field(default=None, max_length=1000)
    preco: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    quantidade: int = Field(ge=0)

    @field_validator("nome")
    @classmethod
    def nome_sem_espacos(cls, valor: str) -> str:
        return validar_nome(valor)

    @field_validator("descricao")
    @classmethod
    def descricao_normalizada(cls, valor: str | None) -> str | None:
        return normalizar_descricao(valor)


# ==================================================
# 4. DADOS DEVOLVIDOS PELA API
# ==================================================

class ProdutoResponse(ProdutoCreate):
    id: int
    model_config = {"from_attributes": True}


# ==================================================
# 5. DADOS PARA ATUALIZAR OS DADOS CADASTRAIS
# ==================================================
# Estoque não pode ser alterado por esta operação.

class ProdutoUpdate(BaseModel):
    nome: str = Field(min_length=1, max_length=150)
    descricao: str | None = Field(default=None, max_length=1000)
    preco: Decimal = Field(gt=0, max_digits=10, decimal_places=2)

    @field_validator("nome")
    @classmethod
    def nome_sem_espacos(cls, valor: str) -> str:
        return validar_nome(valor)

    @field_validator("descricao")
    @classmethod
    def descricao_normalizada(cls, valor: str | None) -> str | None:
        return normalizar_descricao(valor)
