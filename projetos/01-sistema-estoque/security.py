# ==================================================
# AUTENTICAÇÃO DAS OPERAÇÕES ADMINISTRATIVAS
# ==================================================
# A chave é configurada fora do código, pela variável
# API_ADMIN_TOKEN no arquivo .env ou no ambiente do servidor.

import os
import secrets

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


esquema_bearer = HTTPBearer(
    auto_error=False,
    description="Chave de administrador configurada em API_ADMIN_TOKEN.",
)


def exigir_admin(
    credenciais: HTTPAuthorizationCredentials | None = Depends(esquema_bearer),
):
    """Permite alterações somente com uma chave administrativa válida."""
    chave_configurada = os.getenv("API_ADMIN_TOKEN")

    # Falha de forma fechada se a aplicação não tiver uma chave forte configurada.
    if not chave_configurada or len(chave_configurada) < 32:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="A autenticação administrativa não está configurada corretamente.",
        )

    if (
        credenciais is None
        or not secrets.compare_digest(credenciais.credentials, chave_configurada)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticação necessária para esta operação.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return True
