"""Admin web panel: login, stats, links, captures, users."""
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

import config
import db

router = APIRouter(prefix="/admin")
_ser = URLSafeTimedSerializer(config.SECRET_KEY)
COOKIE = "cp_admin"
_MAX_AGE = 60 * 60 * 24 * 7

_ADMIN_HTML = (config.WEB_DIR / "admin.html").read_text(encoding="utf-8")


def _authed(request: Request) -> bool:
    token = request.cookies.get(COOKIE)
    if not token:
        return False
    try:
        _ser.loads(token, max_age=_MAX_AGE)
        return True
    except (BadSignature, SignatureExpired):
        return False


def _guard(request: Request):
    if not _authed(request):
        raise HTTPException(status_code=401, detail="auth required")


@router.get("/", response_class=HTMLResponse)
async def admin_page():
    return HTMLResponse(_ADMIN_HTML, headers={"Cache-Control": "no-store"})


@router.post("/api/login")
async def login(request: Request, response: Response):
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="bad json")
    u = str(body.get("username", ""))
    p = str(body.get("password", ""))
    if u == config.ADMIN_USER and p == config.ADMIN_PASS:
        token = _ser.dumps({"u": u})
        response.set_cookie(COOKIE, token, httponly=True, max_age=_MAX_AGE, samesite="lax")
        return {"ok": True}
    raise HTTPException(status_code=401, detail="invalid credentials")


@router.post("/api/logout")
async def logout(response: Response):
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/api/me")
async def me(request: Request):
    return {"authed": _authed(request)}


@router.get("/api/stats")
async def stats(request: Request):
    _guard(request)
    return db.stats()


@router.get("/api/links")
async def links(request: Request):
    _guard(request)
    return {"links": db.list_links()}


@router.post("/api/links")
async def create_link(request: Request):
    _guard(request)
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="bad json")
    owner = str(body.get("owner", "")).strip()
    label = (body.get("label") or "").strip() or None
    if not owner:
        raise HTTPException(status_code=400, detail="owner required")
    code = db.create_link(owner, label)
    return {"code": code, "url": f"{config.PUBLIC_URL}/c/{code}"}


@router.post("/api/links/{code}/delay")
async def set_link_delay(code: str, request: Request):
    _guard(request)
    try:
        body = await request.json()
    except Exception:
        body = {}
    d = body.get("delay")
    db.set_link_delay(code, None if d is None or d == "" else int(d))
    return {"ok": True}


@router.post("/api/links/{code}/toggle")
async def toggle_link(code: str, request: Request):
    _guard(request)
    return {"enabled": db.toggle_link(code)}


@router.delete("/api/links/{code}")
async def delete_link(code: str, request: Request):
    _guard(request)
    db.delete_link(code)
    return {"ok": True}


@router.get("/api/captures")
async def captures(request: Request):
    _guard(request)
    return {"captures": db.list_captures()}


@router.get("/api/captures/{cid}/media")
async def capture_media(cid: int, request: Request):
    _guard(request)
    row = db.get_capture(cid)
    if not row:
        raise HTTPException(status_code=404, detail="not found")
    path = Path(row["path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="file missing")
    return FileResponse(str(path))


@router.get("/api/users")
async def users(request: Request):
    _guard(request)
    return {"users": db.list_users()}


@router.post("/api/users/{tg_id}/premium")
async def set_premium(tg_id: str, request: Request):
    _guard(request)
    try:
        body = await request.json()
    except Exception:
        body = {}
    db.set_premium(tg_id, 1 if body.get("premium") else 0)
    return {"ok": True}


@router.post("/api/users/{tg_id}/ban")
async def set_ban(tg_id: str, request: Request):
    _guard(request)
    try:
        body = await request.json()
    except Exception:
        body = {}
    db.set_banned(tg_id, 1 if body.get("banned") else 0)
    return {"ok": True}


@router.post("/api/users/{tg_id}/coins")
async def set_coins(tg_id: str, request: Request):
    _guard(request)
    try:
        body = await request.json()
    except Exception:
        body = {}
    if "set" in body and body["set"] not in (None, ""):
        bal = db.set_coins(tg_id, int(body["set"]))
    else:
        bal = db.add_coins(tg_id, int(body.get("delta") or 0))
    return {"ok": True, "coins": bal}


@router.post("/api/users/{tg_id}/delay")
async def set_user_delay(tg_id: str, request: Request):
    _guard(request)
    try:
        body = await request.json()
    except Exception:
        body = {}
    d = body.get("delay")
    db.set_user_delay(tg_id, None if d is None or d == "" else int(d))
    return {"ok": True}
