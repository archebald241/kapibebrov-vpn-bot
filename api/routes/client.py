"""Authenticated client routes. The Telegram id always comes from the session."""

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

from api.dependencies import require_session
from api.presentation import build_client_state
from api.runtime import build_manager
import sb_store

router = APIRouter(prefix="/api/client", tags=["client"])


def _own_account(request: Request):
    session = require_session(request)
    account = sb_store.get_account(session.telegram_id)
    if not account:
        raise HTTPException(status_code=404, detail="No VPN account for this Telegram user")
    return session, account


@router.get("/me")
def me(request: Request):
    _session, account = _own_account(request)
    settings = request.app.state.settings
    cfg = build_manager(settings).read()
    return build_client_state(
        account,
        cfg,
        host=settings.endpoint_host,
        now=datetime.now(timezone.utc),
        subscription_base=settings.origin,
    )


@router.get("/history")
def history(request: Request, limit: int = 10, offset: int = 0):
    _session, account = _own_account(request)
    if limit < 1 or limit > 50:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 50")
    if offset < 0:
        raise HTTPException(status_code=400, detail="offset must be >= 0")
    telegram_id = account["telegram_id"]
    samples = sb_store.list_samples(telegram_id)
    total = sb_store.count_session_events(telegram_id)
    events = sb_store.list_session_events(telegram_id, limit=limit, offset=offset)
    return {
        "traffic": samples,
        "connections": events,
        "connections_total": total,
        "connections_limit": limit,
        "connections_offset": offset,
        "traffic_note": (
            "Трафик суммируется из опросов Clash API примерно раз в 5 секунд. "
            "Байты после последнего опроса и до закрытия потока могут не попасть в сумму. "
            "Накопленное значение переживает рестарт sing-box и не начисляется повторно."
        ),
        "connection_note": (
            "История подключений — это source IP, которые сервер реально видел. "
            "Пустой список значит, что наблюдений ещё не было."
        ),
    }


@router.get("/config")
def config(request: Request):
    state = me(request)
    return {
        "links": [item["link"] for item in state["protocols"] if item.get("link")],
        "outbounds": state["client_config"],
    }
