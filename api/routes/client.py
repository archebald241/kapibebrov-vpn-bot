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
def history(request: Request):
    _session, account = _own_account(request)
    samples = sb_store.list_samples(account["telegram_id"])
    events = sb_store.list_session_events(account["telegram_id"])
    return {
        "traffic": samples,
        "connections": events,
        "traffic_note": (
            "Traffic is summed from Clash API polls about every 5 seconds. "
            "Bytes after the last poll and before a stream closes can be missed. "
            "Stored totals survive a sing-box restart and are not added twice."
        ),
        "connection_note": (
            "Connection history lists source addresses actually observed. "
            "An empty list means no observation has been stored yet."
        ),
    }


@router.get("/config")
def config(request: Request):
    state = me(request)
    return {
        "links": [item["link"] for item in state["protocols"] if item.get("link")],
        "outbounds": state["client_config"],
    }
