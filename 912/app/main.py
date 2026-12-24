import json
from pathlib import Path
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.core.config import settings
from app.core.image_security import validate_and_sanitize_image
from app.services.ai_proxy import (
    RoomInventoryAudit,
    analyze_room_with_vision_ai,
    audit_room_with_vision_ai,
    generate_room_makeover_image,
    locate_gear_on_after_image,
    scan_image_with_vision_ai,
    semantic_search_items,
    suggest_item_placement,
)
from app.services.auth_service import AuthContext, auth_service
from app.services.qr_service import generate_box_qr_png
from app.services.storage_db import UPLOADS_DIR, store

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

limiter = Limiter(key_func=get_remote_address)
_MAKEOVER_RATE_LIMIT = f"{max(settings.ai_makeover_daily_limit, 5)}/day"
_VISION_RATE_LIMIT = f"{max(settings.ai_daily_quota_per_household, 20)}/day"
app = FastAPI(title="AI SmartHome Web App", version="4.5.0")
app.state.limiter = limiter


async def _custom_rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=429,
        content={
            "detail": f"ใช้งานเกินโควตาที่กำหนด ({exc.detail}) กรุณารอรีเซ็ตหรือปรับค่าโควตาใน .env / Render",
            "error": f"Rate limit exceeded: {exc.detail}",
        },
    )


app.add_exception_handler(RateLimitExceeded, _custom_rate_limit_handler)

UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=(self)"
    return response


@app.get("/manifest.json")
def pwa_manifest():
    return FileResponse(STATIC_DIR / "manifest.json", media_type="application/manifest+json")


@app.get("/sw.js")
def pwa_service_worker():
    return FileResponse(
        STATIC_DIR / "sw.js",
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
    )


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse(request=request, name="index.html")


@app.get("/guide", response_class=HTMLResponse)
async def user_guide(request: Request):
    return templates.TemplateResponse(request=request, name="guide.html")


@app.get("/shop", response_class=HTMLResponse)
async def pre_shopping_check(request: Request):
    return templates.TemplateResponse(request=request, name="shop.html")



@app.get("/healthz")
def healthz():
    return {"status": "ok", "version": "4.5.0"}


@app.get("/api/status")
def api_status(request: Request):
    qr_base = (settings.public_base_url or str(request.base_url)).rstrip("/")
    return {
        "version": "4.5.0",
        "auth_enabled": True,
        "db_mode": "supabase" if store.use_supabase else "local_json",
        "ai_mode": settings.ai_vision_model if settings.gemini_api_key else "mock_local",
        "ai_image_model": settings.ai_image_model if settings.gemini_api_key else "mock_local",
        "port": settings.app_port,
        "qr_base_url": qr_base,
    }



security = HTTPBearer(auto_error=False)



def _check_quota_or_429(kind: str, household_id: str) -> dict:
    try:
        return store.consume_ai_quota(kind=kind, household_id=household_id)
    except ValueError as err:
        raise HTTPException(status_code=429, detail=str(err)) from err


def require_auth(
    creds: HTTPAuthorizationCredentials | None = Depends(security),
) -> AuthContext:
    if not creds or not creds.credentials:
        raise HTTPException(status_code=401, detail="กรุณาเข้าสู่ระบบก่อนใช้งาน")
    try:
        return auth_service.verify_token(creds.credentials)
    except ValueError as err:
        raise HTTPException(status_code=401, detail=str(err)) from err


class RegisterBody(BaseModel):
    email: str
    password: str
    invite_code: str = ""
    household_name: str = "บ้านของฉัน"


class LoginBody(BaseModel):
    email: str
    password: str


class RefreshBody(BaseModel):
    refresh_token: str


class JoinHouseholdBody(BaseModel):
    invite_code: str


class HistoryPinBody(BaseModel):
    pin: str = ""


class ForgotPasswordBody(BaseModel):
    email: str


class ChangePasswordBody(BaseModel):
    new_password: str


@app.post("/api/auth/register")
@limiter.limit("10/hour")
def api_auth_register(request: Request, body: RegisterBody):
    try:
        return auth_service.register(
            email=body.email,
            password=body.password,
            invite_code=body.invite_code,
            household_name=body.household_name,
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    except Exception as err:
        raise HTTPException(status_code=500, detail=f"สมัครสมาชิกไม่สำเร็จ: {err}") from err


@app.post("/api/auth/login")
@limiter.limit("20/hour")
def api_auth_login(request: Request, body: LoginBody):
    try:
        return auth_service.login(email=body.email, password=body.password)
    except ValueError as err:
        raise HTTPException(status_code=401, detail=str(err)) from err
    except Exception as err:
        raise HTTPException(status_code=500, detail=f"เข้าสู่ระบบไม่สำเร็จ: {err}") from err


@app.post("/api/auth/refresh")
def api_auth_refresh(body: RefreshBody):
    try:
        return auth_service.refresh(body.refresh_token)
    except ValueError as err:
        raise HTTPException(status_code=401, detail=str(err)) from err


@app.post("/api/auth/forgot-password")
@limiter.limit("5/hour")
def api_auth_forgot_password(request: Request, body: ForgotPasswordBody):
    clean_email = (body.email or "").strip().lower()
    if "@" not in clean_email:
        raise HTTPException(status_code=400, detail="กรุณากรอกอีเมลให้ถูกต้อง")
    redirect_to = (settings.public_base_url or str(request.base_url)).rstrip("/") + "/"
    try:
        auth_service.send_password_reset_email(clean_email, redirect_to)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    except Exception:
        # Avoid leaking whether an email exists or transient SMTP detail
        pass
    return {
        "ok": True,
        "message": "หากอีเมลนี้มีอยู่ในระบบ ระบบได้ส่งลิงก์ตั้งรหัสผ่านใหม่ไปให้แล้ว กรุณาตรวจกล่องจดหมาย (รวมถึงโฟลเดอร์ Spam/Junk)",
    }


@app.post("/api/auth/change-password")
def api_auth_change_password(body: ChangePasswordBody, ctx: AuthContext = Depends(require_auth)):
    try:
        auth_service.change_password(ctx, body.new_password)
        return {"ok": True}
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    except Exception as err:
        raise HTTPException(status_code=500, detail=f"เปลี่ยนรหัสผ่านไม่สำเร็จ: {err}") from err


@app.get("/api/auth/me")
def api_auth_me(ctx: AuthContext = Depends(require_auth)):
    members = auth_service.list_household_members(ctx.household_id)
    return {
        "user": {"id": ctx.user_id, "email": ctx.email},
        "household": {
            "household_id": ctx.household_id,
            "household_name": ctx.household_name,
            "invite_code": ctx.invite_code,
            "role": ctx.role,
            "history_pin_enabled": bool(auth_service.get_history_pin_hash(ctx.household_id)),
        },
        "members": members,
    }


@app.post("/api/household/join")
def api_household_join(body: JoinHouseholdBody, ctx: AuthContext = Depends(require_auth)):
    try:
        house = auth_service.join_household(ctx, body.invite_code)
        members = auth_service.list_household_members(house["household_id"])
        return {"household": house, "members": members}
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@app.post("/api/household/regenerate-invite")
def api_household_regen_invite(ctx: AuthContext = Depends(require_auth)):
    try:
        new_code = auth_service.regenerate_invite_code(ctx)
        return {"invite_code": new_code}
    except ValueError as err:
        raise HTTPException(status_code=403, detail=str(err)) from err


@app.post("/api/household/history-pin")
def api_household_set_history_pin(body: HistoryPinBody, ctx: AuthContext = Depends(require_auth)):
    try:
        enabled = auth_service.set_history_pin(ctx, body.pin)
        return {"history_pin_enabled": enabled}
    except ValueError as err:
        code = 403 if "เจ้าของบ้าน" in str(err) else 400
        raise HTTPException(status_code=code, detail=str(err)) from err


@app.get("/api/rooms")
def api_list_rooms(ctx: AuthContext = Depends(require_auth)):
    return {"rooms": store.list_rooms(household_id=ctx.household_id)}


@app.post("/api/rooms")
def api_create_room(name: str = Form(...), ctx: AuthContext = Depends(require_auth)):
    try:
        created = store.create_room(name, household_id=ctx.household_id)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    return {"name": created, "rooms": store.list_rooms(household_id=ctx.household_id)}


@app.get("/api/items")
def api_list_items(q: str = "", room: str = "", ctx: AuthContext = Depends(require_auth)):
    return {"items": store.list_items(q=q, room=room, household_id=ctx.household_id)}

@app.get("/api/items/alerts")
def api_item_alerts(
    expiry_days: int = 30,
    unused_days: int = 180,
    ctx: AuthContext = Depends(require_auth),
):
    return store.get_lifecycle_alerts(
        household_id=ctx.household_id,
        expiry_days=max(1, min(expiry_days, 365)),
        unused_days=max(7, min(unused_days, 3650)),
    )


@app.post("/api/items/{item_id}/touch")
def api_touch_item(item_id: str, ctx: AuthContext = Depends(require_auth)):
    res = store.touch_item_used(item_id, household_id=ctx.household_id)
    if not res:
        raise HTTPException(status_code=404, detail="ไม่พบรายการสิ่งของ")
    return res


@app.get("/api/ai/quota")
def api_ai_quota(ctx: AuthContext = Depends(require_auth)):
    return store.get_ai_quota_status(household_id=ctx.household_id)



@app.get("/api/items/semantic-search")
@limiter.limit("40/hour")
async def api_semantic_search(request: Request, q: str = "", room: str = "", ctx: AuthContext = Depends(require_auth)):
    clean_q = q.strip()
    if not clean_q:
        return {"items": [], "model_used": "none", "query": ""}
    catalog = await run_in_threadpool(store._list_raw_items, room, ctx.household_id)
    ai_res = await run_in_threadpool(semantic_search_items, clean_q, catalog)
    reason_map = {m.id: m.match_reason for m in ai_res.matches}
    ordered_ids = [m.id for m in ai_res.matches]
    hydrated = await run_in_threadpool(store.hydrate_items_by_ids, ordered_ids, room, ctx.household_id)
    for item in hydrated:
        item["match_reason"] = reason_map.get(item["id"], "")
    return {
        "query": clean_q,
        "model_used": ai_res.model_used,
        "items": hydrated,
    }


@app.post("/api/items")
async def api_create_item(
    name: str = Form(...),
    room: str = Form(...),
    spot: str = Form(...),
    code: str = Form(""),
    category: str = Form("ของใช้ทั่วไป"),
    tip: str = Form(""),
    expires_at: str = Form(""),
    image_path: str = Form(""),
    image_url: str = Form(""),
    photo: UploadFile | None = File(None),
    ctx: AuthContext = Depends(require_auth),
):
    saved_path = image_path
    saved_url = image_url
    if photo and photo.filename:
        raw = await photo.read()
        try:
            clean_bytes, _ = await run_in_threadpool(
                validate_and_sanitize_image, raw, max_dimension=768, max_bytes=settings.max_upload_bytes
            )
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err
        saved_path, saved_url = await run_in_threadpool(store.save_image, clean_bytes, "items", ctx.household_id)

    created = await run_in_threadpool(
        store.create_item,
        {
            "name": name.strip(),
            "room": room.strip(),
            "spot": spot.strip(),
            "code": code.strip().upper(),
            "category": category.strip(),
            "tip": tip.strip(),
            "expires_at": expires_at.strip(),
            "image_path": saved_path,
            "image_url": saved_url,
        },
        ctx.household_id,
    )
    return created


@app.patch("/api/items/{item_id}")
async def api_update_item(
    item_id: str,
    name: str = Form(...),
    room: str = Form(...),
    spot: str = Form(...),
    code: str = Form(""),
    expires_at: str = Form(""),
    photo: UploadFile | None = File(None),
    ctx: AuthContext = Depends(require_auth),
):
    saved_path, saved_url = "", ""
    if photo and photo.filename:
        raw = await photo.read()
        try:
            clean_bytes, _ = await run_in_threadpool(
                validate_and_sanitize_image, raw, max_dimension=768, max_bytes=settings.max_upload_bytes
            )
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err
        saved_path, saved_url = await run_in_threadpool(store.save_image, clean_bytes, "items", ctx.household_id)

    updated = await run_in_threadpool(
        store.update_item,
        item_id,
        {
            "name": name.strip(),
            "room": room.strip(),
            "spot": spot.strip(),
            "code": code.strip().upper(),
            "expires_at": expires_at.strip(),
            "image_path": saved_path,
            "image_url": saved_url,
        },
        ctx.household_id,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="ไม่พบรายการสิ่งของ")
    return updated


@app.delete("/api/items/{item_id}")
def api_delete_item(item_id: str, ctx: AuthContext = Depends(require_auth)):
    ok = store.soft_delete_item(item_id, household_id=ctx.household_id)
    if not ok:
        raise HTTPException(status_code=404, detail="ไม่พบรายการสิ่งของ")
    return {"deleted": True, "id": item_id}


@app.post("/api/items/{item_id}/restore")
def api_restore_item(item_id: str, ctx: AuthContext = Depends(require_auth)):
    ok = store.restore_item(item_id, household_id=ctx.household_id)
    if not ok:
        raise HTTPException(status_code=404, detail="ไม่พบรายการที่ต้องการกู้คืน")
    return {"restored": True, "id": item_id}


@app.post("/api/ai/scan-items")
@limiter.limit("30/hour")
async def api_scan_items(
    request: Request,
    file: UploadFile = File(...),
    mode: str = Form("single"),
    ctx: AuthContext = Depends(require_auth),
):
    raw = await file.read()
    try:
        clean_bytes, _ = await run_in_threadpool(
            validate_and_sanitize_image, raw, max_dimension=768, max_bytes=settings.max_upload_bytes
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err

    await run_in_threadpool(_check_quota_or_429, "vision", ctx.household_id)
    image_path, image_url = await run_in_threadpool(store.save_image, clean_bytes, "items", ctx.household_id)
    rooms = await run_in_threadpool(store.list_rooms, ctx.household_id)
    ai_res = await run_in_threadpool(scan_image_with_vision_ai, clean_bytes, mode, rooms)
    return {
        "model_used": ai_res.model_used,
        "image_path": image_path,
        "image_url": image_url,
        "extracted_items": [it.model_dump() for it in ai_res.extracted_items],
    }


@app.post("/api/ai/suggest-placement")
@limiter.limit("30/hour")
async def api_suggest_placement(
    request: Request,
    item_name: str = Form(""),
    file: UploadFile | None = File(None),
    ctx: AuthContext = Depends(require_auth),
):
    clean_bytes: bytes | None = None
    image_path, image_url = "", ""
    if file and file.filename:
        raw = await file.read()
        try:
            clean_bytes, _ = await run_in_threadpool(
                validate_and_sanitize_image, raw, max_dimension=768, max_bytes=settings.max_upload_bytes
            )
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err
        image_path, image_url = await run_in_threadpool(store.save_image, clean_bytes, "items", ctx.household_id)

    if not item_name.strip() and clean_bytes is None:
        raise HTTPException(status_code=400, detail="กรุณาพิมพ์ชื่อของ หรือถ่ายรูปสิ่งของอย่างน้อย 1 อย่างครับ")

    await run_in_threadpool(_check_quota_or_429, "vision", ctx.household_id)

    rooms = await run_in_threadpool(store.list_rooms, ctx.household_id)
    existing_spots = await run_in_threadpool(store.list_storage_summary, ctx.household_id)
    advice = await run_in_threadpool(
        suggest_item_placement, item_name, clean_bytes, rooms, existing_spots
    )
    payload = advice.model_dump()
    payload["image_path"] = image_path
    payload["image_url"] = image_url
    return payload


@app.get("/api/room-analyses")
def api_list_room_analyses(
    x_history_pin: str = Header(default=""),
    ctx: AuthContext = Depends(require_auth),
):
    pin_enabled, is_valid = auth_service.verify_history_pin(ctx.household_id, x_history_pin)
    if pin_enabled and not x_history_pin.strip():
        count = store.count_room_analyses(limit=None, household_id=ctx.household_id)
        return {"locked": True, "pin_enabled": True, "count": count, "analyses": []}
    if pin_enabled and not is_valid:
        raise HTTPException(status_code=403, detail="รหัส PIN ไม่ถูกต้อง")
    analyses = store.list_room_analyses(limit=None, household_id=ctx.household_id)
    return {"locked": False, "pin_enabled": pin_enabled, "count": len(analyses), "analyses": analyses}


@app.delete("/api/room-analyses/{analysis_id}")
def api_delete_room_analysis(
    analysis_id: str,
    x_history_pin: str = Header(default=""),
    ctx: AuthContext = Depends(require_auth),
):
    pin_enabled, is_valid = auth_service.verify_history_pin(ctx.household_id, x_history_pin)
    if pin_enabled and not is_valid:
        raise HTTPException(status_code=403, detail="กรุณาใส่รหัส PIN ให้ถูกต้องก่อนลบประวัติ")
    ok = store.delete_room_analysis(analysis_id, household_id=ctx.household_id)
    if not ok:
        raise HTTPException(status_code=404, detail="ไม่พบรายการประวัติที่ต้องการลบ")
    return {"deleted": True, "id": analysis_id}


@app.post("/api/ai/audit-room")
@limiter.limit(_VISION_RATE_LIMIT)
async def api_audit_room(
    request: Request,
    files: list[UploadFile] = File(...),
    floorplan: UploadFile | None = File(None),
    room_purpose: str = Form("ห้องเก็บของ / อเนกประสงค์"),
    permanent_items: str = Form(""),
    room_dimensions: str = Form(""),
    analysis_mode: str = Form("standard"),
    angle_labels: list[str] = Form([]),
    ctx: AuthContext = Depends(require_auth),
):
    clean_images: list[bytes] = []
    for f in files[:4]:
        raw = await f.read()
        try:
            cb, _ = await run_in_threadpool(
                validate_and_sanitize_image, raw, max_dimension=1600, max_bytes=settings.max_upload_bytes
            )
            clean_images.append(cb)
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err

    if not clean_images:
        raise HTTPException(status_code=400, detail="กรุณาแนบรูปภาพอย่างน้อย 1 รูป")

    floorplan_bytes: bytes | None = None
    if floorplan is not None:
        raw_fp = await floorplan.read()
        if raw_fp:
            try:
                floorplan_bytes, _ = await run_in_threadpool(
                    validate_and_sanitize_image, raw_fp, max_dimension=1280, max_bytes=settings.max_upload_bytes
                )
            except ValueError as err:
                raise HTTPException(status_code=400, detail=f"ไฟล์ผังห้องไม่ถูกต้อง: {err}") from err

    await run_in_threadpool(_check_quota_or_429, "vision", ctx.household_id)
    clean_mode = "deep" if analysis_mode.strip().lower() == "deep" else "standard"
    audit, model_used = await run_in_threadpool(
        audit_room_with_vision_ai,
        clean_images,
        angle_labels or None,
        room_purpose.strip() or "ห้องเก็บของ / อเนกประสงค์",
        permanent_items.strip(),
        room_dimensions.strip(),
        floorplan_bytes,
        clean_mode,
    )
    return {
        "audit": audit.model_dump(),
        "model_used": model_used,
        "analysis_mode": clean_mode,
    }


@app.post("/api/ai/analyze-room")
@limiter.limit(_VISION_RATE_LIMIT)
async def api_analyze_room(
    request: Request,
    files: list[UploadFile] = File(...),
    floorplan: UploadFile | None = File(None),
    budget_thb: int = Form(1500),
    room_style: str = Form("มินิมอล สบายตา"),
    organizing_profile: str = Form("visible_detailed"),
    room_purpose: str = Form("ห้องเก็บของ / อเนกประสงค์"),
    permanent_items: str = Form(""),
    room_dimensions: str = Form(""),
    analysis_mode: str = Form("standard"),
    audit_json: str = Form(""),
    user_corrections: str = Form(""),
    angle_labels: list[str] = Form([]),
    ctx: AuthContext = Depends(require_auth),
):
    clean_images: list[bytes] = []
    for f in files[:4]:
        raw = await f.read()
        try:
            clean_bytes, _ = await run_in_threadpool(
                validate_and_sanitize_image, raw, max_dimension=1600, max_bytes=settings.max_upload_bytes
            )
            clean_images.append(clean_bytes)
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err

    if not clean_images:
        raise HTTPException(status_code=400, detail="กรุณาแนบรูปภาพอย่างน้อย 1 รูป")

    floorplan_bytes: bytes | None = None
    if floorplan is not None:
        raw_fp = await floorplan.read()
        if raw_fp:
            try:
                floorplan_bytes, _ = await run_in_threadpool(
                    validate_and_sanitize_image, raw_fp, max_dimension=1280, max_bytes=settings.max_upload_bytes
                )
            except ValueError as err:
                raise HTTPException(status_code=400, detail=f"ไฟล์ผังห้องไม่ถูกต้อง: {err}") from err

    precomputed_audit: RoomInventoryAudit | None = None
    if audit_json.strip():
        try:
            precomputed_audit = RoomInventoryAudit.model_validate(json.loads(audit_json))
        except Exception:
            precomputed_audit = None

    safe_budget = max(0, min(budget_thb, 50000))
    clean_style = room_style.strip() or "มินิมอล สบายตา"
    clean_purpose = room_purpose.strip() or "ห้องเก็บของ / อเนกประสงค์"
    clean_permanent = permanent_items.strip()
    clean_dims = room_dimensions.strip()
    clean_corr = user_corrections.strip()
    await run_in_threadpool(_check_quota_or_429, "vision", ctx.household_id)
    clean_mode = "deep" if analysis_mode.strip().lower() == "deep" else "standard"
    rooms = await run_in_threadpool(store.list_rooms, ctx.household_id)
    result = await run_in_threadpool(
        analyze_room_with_vision_ai,
        clean_images,
        safe_budget,
        clean_style,
        rooms,
        angle_labels or None,
        clean_purpose,
        clean_permanent,
        clean_mode,
        clean_dims,
        floorplan_bytes,
        precomputed_audit,
        clean_corr,
        organizing_profile.strip() or "visible_detailed",
    )
    before_paths: list[str] = []
    before_urls: list[str] = []
    for img_b in clean_images:
        bp, bu = await run_in_threadpool(store.save_image, img_b, "rooms", ctx.household_id)
        before_paths.append(bp)
        before_urls.append(bu)
    payload = result.model_dump()
    payload["before_path"] = before_paths[0]
    payload["before_paths"] = before_paths
    payload["angle_labels"] = angle_labels or [f"มุมที่ {i + 1}" for i in range(len(clean_images))]
    analysis_id = await run_in_threadpool(store.save_room_analysis, payload, ctx.household_id)
    payload["analysis_id"] = analysis_id
    payload["before_image_url"] = before_urls[0]
    payload["before_image_urls"] = before_urls
    return payload


@app.post("/api/ai/room-makeover")
@limiter.limit(_MAKEOVER_RATE_LIMIT)
async def api_room_makeover(
    request: Request,
    files: list[UploadFile] | None = File(None),
    file: UploadFile | None = File(None),
    floorplan: UploadFile | None = File(None),
    steps_text: str = Form(""),
    gear_text: str = Form(""),
    room_style: str = Form("มินิมอล สบายตา"),
    organizing_profile: str = Form("visible_detailed"),
    budget_thb: int = Form(1500),
    room_purpose: str = Form("ห้องเก็บของ / อเนกประสงค์"),
    permanent_items: str = Form(""),
    room_dimensions: str = Form(""),
    user_corrections: str = Form(""),
    analysis_id: str = Form(""),
    target_index: int = Form(0),
    view_mode: str = Form("angle"),
    floorplan_layout: str = Form(""),
    angle_labels: list[str] = Form([]),
    ctx: AuthContext = Depends(require_auth),
):
    upload_list = list(files or [])
    if not upload_list and file is not None:
        upload_list = [file]
    clean_images: list[bytes] = []
    for f in upload_list[:4]:
        raw = await f.read()
        try:
            cb, _ = await run_in_threadpool(
                validate_and_sanitize_image, raw, max_dimension=1600, max_bytes=settings.max_upload_bytes
            )
            clean_images.append(cb)
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err
    if not clean_images:
        raise HTTPException(status_code=400, detail="กรุณาแนบรูปห้องอย่างน้อย 1 รูป")

    floorplan_bytes: bytes | None = None
    if floorplan is not None:
        raw_fp = await floorplan.read()
        if raw_fp:
            try:
                floorplan_bytes, _ = await run_in_threadpool(
                    validate_and_sanitize_image, raw_fp, max_dimension=1280, max_bytes=settings.max_upload_bytes
                )
            except ValueError:
                floorplan_bytes = None

    await run_in_threadpool(_check_quota_or_429, "makeover", ctx.household_id)
    has_full_3d_inputs = len(clean_images) >= 2 and floorplan_bytes is not None
    requested_iso = (view_mode or "").strip().lower() == "isometric_3d" or target_index == -1
    if requested_iso and not has_full_3d_inputs:
        raise HTTPException(
            status_code=400,
            detail="โหมดภาพรวม 3D Isometric ต้องมีรูปห้องอย่างน้อย 2 มุม และผังห้อง 2D เพื่อให้ตำแหน่งประตูและเฟอร์นิเจอร์แม่นยำครับ",
        )
    is_iso = True if has_full_3d_inputs else False
    safe_idx = -1 if is_iso else max(0, min(target_index, len(clean_images) - 1))
    resolved_mode = "isometric_3d" if is_iso else "angle"
    steps = [s.strip() for s in steps_text.split("||") if s.strip()]
    gear_names = [g.strip() for g in gear_text.split("||") if g.strip()]
    master_after_bytes, master_after_label = (None, "")
    if analysis_id:
        master_after_bytes, master_after_label = await run_in_threadpool(
            store.get_master_after_image_bytes, analysis_id, safe_idx, ctx.household_id
        )
    img_bytes, model_used, msg = await run_in_threadpool(
        generate_room_makeover_image,
        clean_images,
        steps,
        gear_names,
        room_style.strip() or "มินิมอล สบายตา",
        safe_idx,
        angle_labels or None,
        room_purpose.strip() or "ห้องเก็บของ / อเนกประสงค์",
        permanent_items.strip(),
        room_dimensions.strip(),
        user_corrections.strip(),
        floorplan_bytes,
        max(0, min(budget_thb, 50000)),
        organizing_profile.strip() or "visible_detailed",
        resolved_mode,
        master_after_bytes,
        master_after_label,
        floorplan_layout.strip(),
    )
    if not img_bytes:
        raise HTTPException(status_code=422, detail=msg)

    before_src_bytes = clean_images[0] if is_iso else clean_images[safe_idx]
    target_before_path, _ = await run_in_threadpool(store.save_image, before_src_bytes, "rooms", ctx.household_id)
    chosen_label = (
        "🏠 ภาพรวมทั้งห้อง (3D Isometric)"
        if is_iso
        else (
            angle_labels[safe_idx]
            if angle_labels and safe_idx < len(angle_labels)
            else f"มุมที่ {safe_idx + 1}"
        )
    )

    after_path, after_url = await run_in_threadpool(store.save_image, img_bytes, "makeovers", ctx.household_id)
    pins = await run_in_threadpool(locate_gear_on_after_image, img_bytes, gear_names)
    pins_dicts = [p.model_dump() for p in pins]
    if analysis_id:
        await run_in_threadpool(
            store.attach_makeover_to_analysis,
            analysis_id,
            after_path,
            model_used,
            pins_dicts,
            target_before_path,
            safe_idx,
            chosen_label,
            ctx.household_id,
        )

    master_note = (
        f" • ล็อกโทนตามต้นแบบ ({master_after_label})"
        if (master_after_bytes and is_iso)
        else (f" • ซิงก์แบบจาก {master_after_label}" if master_after_bytes else "")
    )
    mode_note = "ภาพรวมทั้งห้อง 3D Isometric รวมจากทุกมุมที่แนบ" if is_iso else "โครงสร้างห้องอ้างอิงจากภาพเดิม"
    return {
        "after_image_url": after_url,
        "model_used": model_used,
        "pins": pins_dicts,
        "view_mode": resolved_mode,
        "used_master_ref": bool(master_after_bytes),
        "master_ref_label": master_after_label,
        "note": f"ภาพจำลองแนวทางจัดเก็บโดย AI ({mode_note}{master_note} • บันทึกไว้ในประวัติแล้ว)",
    }


@app.get("/api/containers/{short_code}/qr.png")
def api_box_qr(short_code: str, request: Request):
    base = (settings.public_base_url or str(request.base_url)).rstrip("/")
    target_url = f"{base}/?box={short_code.upper()}"
    png_bytes = generate_box_qr_png(target_url)
    return Response(content=png_bytes, media_type="image/png")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=settings.app_port, reload=True)
