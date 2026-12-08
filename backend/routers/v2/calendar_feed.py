"""Feed iCal por membresia de la API v2 (issue #128).

- `me_router` (`/v2/me/calendar-feed`): alta, regeneracion, estado y revocacion del token propio.
  Autenticado con `auth.get_verified_user`; la empresa sale solo del claim `cid`.
- `feed_router` (`/v2/calendar-feed/{token}.ics`): publico, sin sesion. El token es la unica credencial.
  Cualquier token que no sirva responde 404 con el mismo cuerpo y cabeceras, para no revelar cual fue la causa.
"""

from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse

from routers.v2 import calendar_feed_deps as deps
from routers.v2 import calendar_feed_schemas as schemas

_CABECERAS_PRIVADAS = {"Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer"}
# Ruta publica tal como la sirve el gateway (prefijo /api). Debe coincidir con la location
# `^~ /api/v2/calendar-feed/` de gateway/nginx.conf y nginx.dev.conf (R-ACC-100).
_PREFIJO_URL_FEED = "/api/v2/calendar-feed/"

me_router = APIRouter(prefix="/me/calendar-feed", tags=["v2-calendar-feed"])
feed_router = APIRouter(prefix="/calendar-feed", tags=["v2-calendar-feed"])


@me_router.get("", response_model=schemas.CalendarFeedStatusOut)
async def get_calendar_feed_status(
    owner: deps.FeedOwner = Depends(deps.get_feed_owner),
    use_case=Depends(deps.get_calendar_feed_token_status_use_case),
):
    result = await use_case.execute(user_id=owner.user_id, company_id=owner.company_id)
    return schemas.CalendarFeedStatusOut(active=result.active, created_at=result.created_at)


@me_router.post("", status_code=201, response_model=schemas.CalendarFeedCreatedOut)
async def create_calendar_feed_token(
    owner: deps.FeedOwner = Depends(deps.get_feed_owner),
    use_case=Depends(deps.get_create_calendar_feed_token_use_case),
):
    result = await use_case.execute(user_id=owner.user_id, company_id=owner.company_id)
    return schemas.CalendarFeedCreatedOut(
        token=result.token,
        url_path=f"{_PREFIJO_URL_FEED}{result.token}.ics",
        created_at=result.created_at,
    )


@me_router.delete("", status_code=204)
async def revoke_calendar_feed_token(
    owner: deps.FeedOwner = Depends(deps.get_feed_owner),
    use_case=Depends(deps.get_revoke_calendar_feed_token_use_case),
):
    await use_case.execute(user_id=owner.user_id, company_id=owner.company_id)
    return Response(status_code=204)


@feed_router.get("/{token}.ics")
async def get_calendar_feed(token: str, use_case=Depends(deps.get_calendar_feed_use_case)):
    ics = await use_case.execute(token)
    if ics is None:
        return JSONResponse({"detail": "Not Found"}, status_code=404, headers=_CABECERAS_PRIVADAS)
    return Response(
        content=ics,
        media_type="text/calendar; charset=utf-8",
        headers={**_CABECERAS_PRIVADAS, "Content-Disposition": 'inline; filename="turnos.ics"'},
    )
