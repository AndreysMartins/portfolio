# ==================================================
# 1. IMPORTAÇÕES
# ==================================================

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


# ==================================================
# 2. DADOS PARA REGISTRAR UMA MOVIMENTAÇÃO
# ==================================================
# O identificador e a quantidade precisam ser inteiros positivos.
# O tipo é determinado pela rota de entrada ou saída.

class MovimentacaoCreate(BaseModel):
    produto_id: int = Field(gt=0)
    quantidade: int = Field(gt=0)


# ==================================================
# 3. DADOS DEVOLVIDOS PELA API
# ==================================================

class MovimentacaoResponse(BaseModel):
    id: int
    produto_id: int | None
    produto_nome: str
    tipo: Literal["entrada", "saida"]
    quantidade: int
    data_hora: datetime
    estoque_apos_movimentacao: int | None
