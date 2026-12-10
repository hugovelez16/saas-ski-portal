"""Asistente de ayuda de la API v2 (`/api/v2/assistant/ask`, #251).

El rol efectivo lo fija `auth._attach_context` desde BD (R-ACC-03, ADR-0013); el cuerpo no influye en el rol.
El numero de peticiones por usuario esta limitado por minuto y por dia (#253, R-ACC-90); la cuenta es por usuario autenticado.
"""

import auth
from fastapi import APIRouter, Depends
from src.assistant.domain.assistant import ConversationTurn

from routers.v2 import assistant_schemas
from routers.v2 import deps as v2_deps

router = APIRouter(prefix="/assistant", tags=["v2-assistant"])


@router.post("/ask", response_model=assistant_schemas.AssistantAskOut)
async def ask_assistant(
    body: assistant_schemas.AssistantAskIn,
    current_user=Depends(auth.get_verified_user),
    use_case=Depends(v2_deps.get_ask_assistant_use_case),
    rate_limiter=Depends(v2_deps.get_assistant_rate_limiter),
):
    rate_limiter.check(str(current_user.id))
    respuesta = await use_case.execute(
        is_platform_admin=bool(getattr(current_user, "is_platform_admin", False)),
        membership_role=getattr(current_user, "active_role", None),
        question=body.question,
        history=[ConversationTurn(role=turno.role, content=turno.content) for turno in body.history],
    )
    return assistant_schemas.AssistantAskOut(answer=respuesta)
