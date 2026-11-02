"""Per-user AmneziaWG configs. Another user's id never selects a row."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from api.dependencies import require_admin, require_session
from panel_client import PanelClient
from services.awg import (
    AwgError,
    assign_client,
    configuration_owned,
    create_owned,
    delete_owned,
    list_owned,
    list_unlinked,
    set_enabled,
    set_max_configs,
)

router = APIRouter(prefix="/api/client/awg", tags=["awg"])
admin_router = APIRouter(prefix="/api/admin", tags=["awg-admin"])


def _panel() -> PanelClient:
    return PanelClient()


def _call(action):
    try:
        return action(_panel())
    except AwgError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc


@router.get("")
def owned(request: Request):
    session = require_session(request)
    return _call(lambda panel: list_owned(session.telegram_id, panel))


@router.post("")
def create(request: Request):
    session = require_session(request)
    return _call(lambda panel: create_owned(session.telegram_id, panel))


@router.get("/{config_id}")
def configuration(config_id: int, request: Request):
    session = require_session(request)
    return _call(lambda panel: configuration_owned(session.telegram_id, config_id, panel))


@router.delete("/{config_id}")
def remove(config_id: int, request: Request):
    session = require_session(request)

    def action(panel):
        delete_owned(session.telegram_id, config_id, panel)
        return {"deleted": True}

    return _call(action)


class AssignBody(BaseModel):
    client_id: str = Field(min_length=1, max_length=80)


class LimitBody(BaseModel):
    max_configs: int = Field(ge=0, le=1000)


def _admin_call(action):
    try:
        return action(_panel())
    except AwgError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc


@admin_router.get("/awg/unlinked")
def unlinked(request: Request):
    require_admin(request)
    return {"clients": _admin_call(list_unlinked)}


@admin_router.get("/users/{telegram_id}/awg")
def admin_owned(telegram_id: int, request: Request):
    require_admin(request)
    return _admin_call(lambda panel: list_owned(telegram_id, panel))


@admin_router.post("/users/{telegram_id}/awg")
def admin_create(telegram_id: int, request: Request):
    require_admin(request)
    return _admin_call(lambda panel: create_owned(telegram_id, panel))


@admin_router.post("/users/{telegram_id}/awg/limit")
def admin_limit(telegram_id: int, body: LimitBody, request: Request):
    require_admin(request)
    return _admin_call(lambda panel: set_max_configs(telegram_id, body.max_configs, panel))


@admin_router.post("/users/{telegram_id}/awg/assign")
def admin_assign(telegram_id: int, body: AssignBody, request: Request):
    require_admin(request)
    return _admin_call(lambda panel: assign_client(telegram_id, body.client_id, panel))


@admin_router.post("/users/{telegram_id}/awg/{config_id}/enable")
def admin_enable(telegram_id: int, config_id: int, request: Request):
    require_admin(request)
    return _admin_call(lambda panel: set_enabled(telegram_id, config_id, True, panel))


@admin_router.post("/users/{telegram_id}/awg/{config_id}/disable")
def admin_disable(telegram_id: int, config_id: int, request: Request):
    require_admin(request)
    return _admin_call(lambda panel: set_enabled(telegram_id, config_id, False, panel))


@admin_router.delete("/users/{telegram_id}/awg/{config_id}")
def admin_remove(telegram_id: int, config_id: int, request: Request):
    require_admin(request)

    def action(panel):
        delete_owned(telegram_id, config_id, panel)
        return list_owned(telegram_id, panel)

    return _admin_call(action)
