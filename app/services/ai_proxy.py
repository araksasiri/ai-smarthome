import json
from typing import Any
from pydantic import BaseModel, Field
from app.core.config import settings
from app.services.store_links import build_store_links
from app.services.playbook_service import (
    build_makeover_visual_directive,
    build_pass1_playbook_prompt,
    build_pass2_playbook_prompt,
    resolve_profile,
    resolve_room_rule,
)


class ExtractedItem(BaseModel):
    name: str
    category: str = "ของใช้ทั่วไป"
    suggested_room: str = "ห้องนั่งเล่น"
    suggested_frequency: str = "ใช้สัปดาห์ละครั้ง"
    suggested_space_method: str = "วางแนวตั้งหรือใส่กล่องมีป้ายชื่อ"
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)


class ScanItemsResponse(BaseModel):
    model_used: str
    extracted_items: list[ExtractedItem]


class StoreLink(BaseModel):
    store: str
    url: str


class RecommendedGearAI(BaseModel):
    name: str
    quantity: int = Field(default=1, ge=1, le=20)
    size_hint: str = "ขนาดกลาง"
    reason: str = "ช่วยจัดระเบียบและประหยัดพื้นที่"
    estimated_price_thb: int = Field(default=199, ge=0, le=50000)
    search_query: str = ""


class RecommendedGear(RecommendedGearAI):
    store_links: list[StoreLink] = Field(default_factory=list)


class ZoneAuditItem(BaseModel):
    zone_name: str
    items_found: list[str] = Field(default_factory=list)
    estimated_volume: str = "ปานกลาง"
    clutter_cause: str = "วางซ้อนกันไม่มีภาชนะแยก"


class RoomInventoryAudit(BaseModel):
    zones: list[ZoneAuditItem] = Field(default_factory=list)
    permanent_constraints: list[str] = Field(default_factory=list)
    available_wall_or_floor_spaces: list[str] = Field(default_factory=list)
    out_of_place_items: list[str] = Field(default_factory=list)
    flat_surface_issues: list[str] = Field(default_factory=list)
    total_items_detected: int = Field(default=0, ge=0, le=200)


class RoomAnalysisAIOutput(BaseModel):
    clutter_score: int = Field(default=70, ge=0, le=100)
    flat_surface_score: int = Field(default=55, ge=0, le=100)
    summary: str
    steps: list[str]
    out_of_place_items: list[str] = Field(default_factory=list)
    diy_zero_baht_tips: list[str] = Field(default_factory=list)
    extracted_items: list[ExtractedItem]
    recommended_gear: list[RecommendedGearAI] = Field(default_factory=list)
    phase2_gear: list[RecommendedGearAI] = Field(default_factory=list)
    budget_sufficiency_note: str = ""


class RoomAnalysisResponse(BaseModel):
    model_used: str
    budget_thb: int = 1500
    room_style: str = "มินิมอล สบายตา"
    organizing_profile: str = "visible_detailed"
    organizing_profile_label: str = "เห็นชัด แยกหมวดเป๊ะ (สายระบบ)"
    room_purpose: str = "ห้องเก็บของ / อเนกประสงค์"
    permanent_items: str = ""
    analysis_mode: str = "standard"
    estimated_total_thb: int = 0
    phase2_total_thb: int = 0
    budget_sufficiency_note: str = ""
    clutter_score: int = Field(default=70, ge=0, le=100)
    flat_surface_score: int = Field(default=55, ge=0, le=100)
    summary: str
    steps: list[str]
    out_of_place_items: list[str] = Field(default_factory=list)
    diy_zero_baht_tips: list[str] = Field(default_factory=list)
    inventory_zones: list[ZoneAuditItem] = Field(default_factory=list)
    extracted_items: list[ExtractedItem]
    recommended_gear: list[RecommendedGear] = Field(default_factory=list)
    phase2_gear: list[RecommendedGear] = Field(default_factory=list)


class GearPin(BaseModel):
    index: int = Field(ge=1, le=20)
    name: str
    x_pct: float = Field(default=50.0, ge=5.0, le=95.0)
    y_pct: float = Field(default=50.0, ge=5.0, le=95.0)
    placement_note: str = "วางในตำแหน่งที่แนะนำ"


# ---------- Phase 3: Smart Placement Advisor & Semantic Search ----------
class PlacementAlternative(BaseModel):
    room: str
    spot: str
    box_code: str = ""
    reason: str = ""


class PlacementAdviceAI(BaseModel):
    detected_item_name: str
    category: str = "ของใช้ทั่วไป"
    recommended_room: str = "ห้องทำงาน"
    recommended_spot: str = "ชั้นวางของ"
    recommended_box_code: str = ""
    is_existing_box: bool = False
    reason: str
    space_tip: str = "เก็บแยกหมวดหมู่และติดป้ายรหัสกล่อง"
    alternatives: list[PlacementAlternative] = Field(default_factory=list)


class PlacementAdviceResponse(PlacementAdviceAI):
    model_used: str


class SemanticMatch(BaseModel):
    id: str
    relevance_score: float = Field(default=0.8, ge=0.0, le=1.0)
    match_reason: str


class SemanticSearchResult(BaseModel):
    model_used: str
    matches: list[SemanticMatch] = Field(default_factory=list)


def _attach_store_links_and_total(
    gear_list: list[RecommendedGearAI],
) -> tuple[list[RecommendedGear], int]:
    total = 0
    enriched: list[RecommendedGear] = []
    for g in gear_list:
        query = (g.search_query or g.name).strip()
        links = [StoreLink(**link) for link in build_store_links(query)]
        item = RecommendedGear(
            name=g.name,
            quantity=g.quantity,
            size_hint=g.size_hint,
            reason=g.reason,
            estimated_price_thb=g.estimated_price_thb,
            search_query=query,
            store_links=links,
        )
        total += item.quantity * item.estimated_price_thb
        enriched.append(item)
    return enriched, total


def scan_image_with_vision_ai(
    image_bytes: bytes,
    mode: str = "single",
    available_rooms: list[str] | None = None,
) -> ScanItemsResponse:
    """Model-agnostic Vision AI proxy using google-genai with Pydantic validation."""
    rooms_list = available_rooms or ["ห้องนอน", "ห้องทำงาน", "ห้องนั่งเล่น", "ห้องครัว", "ห้องเก็บของ"]
    if not settings.gemini_api_key:
        if mode == "batch_box":
            return ScanItemsResponse(
                model_used="mock-local-dev",
                extracted_items=[
                    ExtractedItem(
                        name="สายชาร์จและอแดปเตอร์ (โหมดทดสอบ — ใส่ GEMINI_API_KEY เพื่อสแกนจริง)",
                        category="อุปกรณ์อิเล็กทรอนิกส์และสายไฟ",
                        suggested_room="ห้องทำงาน",
                        suggested_space_method="ม้วนรัดสายแยกซองซิปล็อก",
                        confidence=0.93,
                    ),
                    ExtractedItem(
                        name="อุปกรณ์สำนักงานขนาดเล็ก (โหมดทดสอบ)",
                        category="เอกสารและเครื่องเขียน",
                        suggested_room="ห้องทำงาน",
                        suggested_space_method="ใช้ถาดแบ่งช่องในลิ้นชัก",
                        confidence=0.89,
                    ),
                ],
            )
        return ScanItemsResponse(
            model_used="mock-local-dev",
            extracted_items=[
                ExtractedItem(
                    name="สิ่งของจากภาพถ่าย (โหมดทดสอบ — ใส่ GEMINI_API_KEY ใน .env)",
                    category="ของใช้ทั่วไป",
                    suggested_room=rooms_list[0],
                    suggested_space_method="ใส่กล่องซ้อนพร้อมติดป้ายรหัส",
                    confidence=0.92,
                )
            ],
        )

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.gemini_api_key)
    mode_hint = (
        "ภาพนี้คือภาพรวมของหลายชิ้นในกล่อง/ลิ้นชัก ให้แยกรายการสิ่งของเด่นๆ ออกมาทั้งหมด (สูงสุด 10 รายการ)"
        if mode == "batch_box"
        else "ภาพนี้คือสิ่งของ 1 ชิ้น ให้ระบุชื่อและรายละเอียดของชิ้นนี้"
    )
    prompt = (
        f"คุณคือผู้ช่วยจัดระเบียบบ้านอัจฉริยะ {mode_hint} "
        f"ตอบเป็น JSON Array ภาษาไทยเท่านั้น โดยเลือก suggested_room จาก {rooms_list} "
        "และแนะนำ suggested_space_method ที่สั้นกระชับทำตามได้จริง"
    )
    resp = client.models.generate_content(
        model=settings.ai_vision_model,
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
            prompt,
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=list[ExtractedItem],
            temperature=0.2,
        ),
    )
    parsed = [ExtractedItem.model_validate(item) for item in json.loads(resp.text or "[]")]
    return ScanItemsResponse(model_used=settings.ai_vision_model, extracted_items=parsed)


def _build_room_image_parts(
    images_bytes: list[bytes],
    angle_labels: list[str] | None,
    floorplan_bytes: bytes | None,
    room_dimensions: str,
) -> list[Any]:
    from google.genai import types

    labels = angle_labels or [f"มุมที่ {i + 1}" for i in range(len(images_bytes[:4]))]
    parts: list[Any] = []
    for idx, b in enumerate(images_bytes[:4]):
        lbl = labels[idx] if idx < len(labels) else f"มุมที่ {idx + 1}"
        parts.append(f"[ภาพถ่ายห้อง {lbl}]")
        parts.append(types.Part.from_bytes(data=b, mime_type="image/jpeg"))
    if floorplan_bytes:
        dim_hint = f" (ขนาดห้อง: {room_dimensions})" if room_dimensions.strip() else ""
        parts.append(
            f"[ภาพผังห้องมุมมองด้านบน 2D Top-Down Floorplan{dim_hint} — "
            "ใช้ภาพนี้เป็นความจริงหลักเรื่องตำแหน่งเฟอร์นิเจอร์ ความลึกของห้อง และของที่ถูกบังในภาพถ่าย]"
        )
        parts.append(types.Part.from_bytes(data=floorplan_bytes, mime_type="image/jpeg"))
    return parts


def _call_vision_with_fallback(
    client: Any,
    target_model: str,
    parts_payload: list[Any],
    schema: Any,
    temp: float,
) -> tuple[str, str]:
    from google.genai import types

    try:
        r = client.models.generate_content(
            model=target_model,
            contents=parts_payload,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=schema,
                temperature=temp,
            ),
        )
        return r.text or "{}", target_model
    except Exception:
        if target_model != settings.ai_vision_model:
            r = client.models.generate_content(
                model=settings.ai_vision_model,
                contents=parts_payload,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=temp,
                ),
            )
            return r.text or "{}", f"{settings.ai_vision_model} (fallback)"
        raise


def audit_room_with_vision_ai(
    images_bytes: list[bytes],
    angle_labels: list[str] | None = None,
    room_purpose: str = "ห้องเก็บของ / อเนกประสงค์",
    permanent_items: str = "",
    room_dimensions: str = "",
    floorplan_bytes: bytes | None = None,
    analysis_mode: str = "standard",
) -> tuple[RoomInventoryAudit, str]:
    """Pass 1 standalone: audits all zones, volumes, permanent furniture & open spaces across 1-4 photos + optional 2D floorplan."""
    clean_purpose = (room_purpose or "ห้องเก็บของ / อเนกประสงค์").strip()
    clean_permanent = (permanent_items or "").strip()
    clean_dims = (room_dimensions or "").strip()
    mode_norm = "deep" if (analysis_mode or "").strip().lower() == "deep" else "standard"

    if not settings.gemini_api_key:
        mock_audit = RoomInventoryAudit(
            zones=[
                ZoneAuditItem(
                    zone_name="โซนม้านั่งไม้และด้านหน้า (โหมดทดสอบ)",
                    items_found=["กล่องพัสดุ", "กระเป๋าผ้า", "ของใช้เบ็ดเตล็ด"],
                    estimated_volume="ประมาณ 90 ลิตร (3–4 กอง)",
                    clutter_cause="วางซ้อนทับบนพื้นผิวแนวนอน",
                ),
                ZoneAuditItem(
                    zone_name="โซนมุมขวาและพื้นห้อง (โหมดทดสอบ)",
                    items_found=["กระเป๋าเดินทาง", "กล่องกระดาษซ้อน", "อุปกรณ์สำนักงาน"],
                    estimated_volume="ประมาณ 150 ลิตร",
                    clutter_cause="ไม่มีชั้นวางแนวตั้ง",
                ),
            ],
            permanent_constraints=["ตู้กระจก", "ม้านั่งไม้ยาว", "ปริ้นเตอร์"],
            available_wall_or_floor_spaces=["พื้นที่เหนือตู้กระจก", "ใต้ม้านั่งไม้ยาว", "ผนังว่างด้านขวา"],
            out_of_place_items=["กล่องพัสดุเปล่าค้างปี (ควรคัดทิ้ง/รีไซเคิล)", "สายชาร์จเก่าไม่ทราบเครื่อง (ควรย้ายไปรวมกล่องไอที)"],
            flat_surface_issues=["มีของวางซ้อนบนม้านั่งไม้และพื้นทางเดิน"],
            total_items_detected=12,
        )
        return mock_audit, "mock-local-dev"

    from google import genai

    client = genai.Client(api_key=settings.gemini_api_key)
    target_model = settings.ai_deep_vision_model if mode_norm == "deep" else settings.ai_vision_model
    image_parts = _build_room_image_parts(images_bytes, angle_labels, floorplan_bytes, clean_dims)

    perm_line = (
        f"ข้อจำกัด/บริบทเพิ่มเติมที่เจ้าของห้องระบุ (ของที่ห้ามย้ายออก หรือเฟอร์นิเจอร์/ของที่ถูกบังมองไม่เห็นในภาพ): {clean_permanent}"
        if clean_permanent
        else "เจ้าของห้องไม่ได้ระบุข้อจำกัดพิเศษ (ให้สังเกตเฟอร์นิเจอร์ถาวรหรือของชิ้นใหญ่เช่นตู้/เครื่องใช้ไฟฟ้าจากในภาพเอง)"
    )
    dim_line = f"ขนาดห้องโดยประมาณ: {clean_dims}" if clean_dims else "ขนาดห้อง: ไม่ระบุ (ให้ประเมินสัดส่วนจากเฟอร์นิเจอร์ในภาพ)"
    fp_line = (
        "มีภาพผังห้องมุมมองด้านบน (2D Floorplan) แนบมาด้วย ให้ใช้ผังนี้เชื่อมความลึก (Z-axis) และตำแหน่งเฟอร์นิเจอร์ที่อาจถูกบังในภาพถ่าย"
        if floorplan_bytes
        else ""
    )

    pass1_prompt = (
        "คุณคือผู้เชี่ยวชาญสำรวจพื้นที่ห้อง (Pass 1: Zone-by-Zone Inventory Audit)\n"
        f"ลักษณะการใช้งานห้องนี้: {clean_purpose}\n"
        f"{dim_line}\n"
        f"{perm_line}\n"
        + (f"{fp_line}\n" if fp_line else "")
        + f"\nกรุณาสแกนภาพถ่ายทั้ง {len(images_bytes[:4])} มุมด้านบนอย่างละเอียดทุกตารางนิ้ว โดยยึดภาพมุมที่เห็นจุดรกและพื้นที่หลักชัดสุด + ผัง 2D (ถ้ามี) เป็นแกนหลักเชื่อมมิติทั้งห้องแล้วรวมมุมที่ซ้อนทับกันไม่ให้นับซ้ำ:\n"
        "กฎพิกัดโซน: ตั้งชื่อโซนให้ผูกกับทิศผนังชัดเจน (เช่น ผนังหลัง (BACK WALL) ซ้าย/กลาง/ขวา, ผนังซ้าย (LEFT WALL), ผนังขวา (RIGHT WALL), พื้นที่กลาง/หน้าห้อง) เพื่อใช้เป็นพิมพ์เขียวเดียวกันทั้งห้อง\n"
        "1) zones: แบ่งพื้นที่ออกเป็น 3-6 โซนที่เห็นจริงในภาพ/ผังห้อง พร้อมระบุรายการกลุ่มสิ่งของที่พบในแต่ละโซน "
        "(items_found), ปริมาณโดยประมาณเป็นลิตรหรือจำนวนกอง/กล่อง (estimated_volume), และสาเหตุที่รก (clutter_cause)\n"
        "2) permanent_constraints: รายการเฟอร์นิเจอร์ถาวรหรือของชิ้นใหญ่ที่ควรคงไว้ในห้อง (เช่น ตู้กระจก กระเป๋าเดินทาง ปริ้นเตอร์ ม้านั่ง โต๊ะด้านหลัง)\n"
        "3) available_wall_or_floor_spaces: พื้นที่ว่างที่ยังใช้ประโยชน์ได้ เช่น พื้นที่เหนือตู้ ผนังว่างด้านซ้าย/ขวา ใต้โต๊ะ/ใต้ม้านั่ง\n"
        "4) out_of_place_items: รายการ 'ของผิดห้อง' ที่ไม่เกี่ยวกับหน้าที่ของห้องนี้ พร้อมวงเล็บสั้นๆ ว่าควรย้ายไปห้องไหนหรือคัดทิ้ง (ถ้าไม่มีให้ใส่ [])\n"
        "5) flat_surface_issues: จุดที่มีของวางค้างบนพื้น โต๊ะ หรือเคาน์เตอร์จนกีดขวางพื้นที่แนวราบ (เช่น บนโต๊ะทำงาน พื้นทางเดิน หัวเตียง)\n"
        "6) total_items_detected: จำนวนกลุ่มสิ่งของ/ภาชนะที่นับได้รวมทั้งห้อง\n"
        + build_pass1_playbook_prompt(clean_purpose)
        + "ตอบเป็น JSON ภาษาไทยเท่านั้น"
    )
    pass1_raw, used_model = _call_vision_with_fallback(client, target_model, image_parts + [pass1_prompt], RoomInventoryAudit, 0.15)
    audit = RoomInventoryAudit.model_validate(json.loads(pass1_raw or "{}"))
    return audit, used_model


def analyze_room_with_vision_ai(
    images_bytes: list[bytes],
    budget_thb: int = 1500,
    room_style: str = "มินิมอล สบายตา",
    available_rooms: list[str] | None = None,
    angle_labels: list[str] | None = None,
    room_purpose: str = "ห้องเก็บของ / อเนกประสงค์",
    permanent_items: str = "",
    analysis_mode: str = "standard",
    room_dimensions: str = "",
    floorplan_bytes: bytes | None = None,
    precomputed_audit: RoomInventoryAudit | None = None,
    user_corrections: str = "",
    organizing_profile: str = "visible_detailed",
) -> RoomAnalysisResponse:
    """2-Stage Vision Pipeline with optional Human-in-the-Loop Pass 1 audit & 2D floorplan."""
    rooms_list = available_rooms or ["ห้องนอน", "ห้องทำงาน", "ห้องนั่งเล่น", "ห้องครัว", "ห้องเก็บของ"]
    clean_purpose = (room_purpose or "ห้องเก็บของ / อเนกประสงค์").strip()
    clean_permanent = (permanent_items or "").strip()
    clean_dims = (room_dimensions or "").strip()
    clean_corr = (user_corrections or "").strip()
    mode_norm = "deep" if (analysis_mode or "").strip().lower() == "deep" else "standard"
    prof_key, prof_cfg = resolve_profile(organizing_profile)
    prof_label = prof_cfg.get("label", prof_key)
    _, room_rule = resolve_room_rule(clean_purpose)
    is_zero_baht = int(budget_thb) <= 0

    if not settings.gemini_api_key:
        audit = precomputed_audit or audit_room_with_vision_ai(
            images_bytes, angle_labels, clean_purpose, clean_permanent, clean_dims, floorplan_bytes, mode_norm
        )[0]
        mock_gear = [
            RecommendedGearAI(
                name="กล่องเก็บของพลาสติกใส 45-50 ลิตร มีฝาล็อก",
                quantity=4,
                size_hint="52 × 36 × 29 ซม.",
                reason="ใส่ของชิ้นกลาง-ใหญ่และซ้อนแนวตั้งได้ มองเห็นของข้างในโดยไม่ต้องเปิด",
                estimated_price_thb=269,
                search_query="กล่องเก็บของพลาสติกใส 50 ลิตร ฝาล็อก",
            ),
            RecommendedGearAI(
                name="ชั้นวางของเหล็กอเนกประสงค์ 4 ชั้น",
                quantity=1,
                size_hint="80 × 40 × 150 ซม.",
                reason="เพิ่มพื้นที่จัดเก็บแนวตั้งในโซนผนังว่างโดยไม่บังเฟอร์นิเจอร์เดิม",
                estimated_price_thb=890,
                search_query="ชั้นวางของเหล็ก 4 ชั้น 80x40x150",
            ),
        ]
        mock_phase2 = [
            RecommendedGearAI(
                name="กล่องผ้าจัดระเบียบพับได้มีป้ายชื่อ (เซ็ต 3 ใบ)",
                quantity=1,
                size_hint="35 × 25 × 20 ซม.",
                reason="เฟส 2: เก็บของจุกจิกและเสื้อผ้า/ผ้าสำรองบนชั้นวางให้ดูเรียบร้อย",
                estimated_price_thb=350,
                search_query="กล่องผ้าจัดระเบียบพับได้มีฝาปิด",
            ),
        ]
        enriched, total = ([], 0) if is_zero_baht else _attach_store_links_and_total(mock_gear)
        enriched_p2, total_p2 = _attach_store_links_and_total(mock_phase2)
        mock_diy = list(room_rule.get("diy_zero_baht", [])) or [
            "ใช้กล่องรองเท้าหรือกล่องพัสดุตัดเป็นช่องแบ่งในลิ้นชักแทนการซื้อตัวแบ่งสำเร็จรูป",
            "ใช้ถาดที่มีในบ้านเป็น 'ถาดจำกัดเขต 10-15%' บนโต๊ะเพื่อคุมพื้นที่แนวราบให้โล่ง",
        ]
        return RoomAnalysisResponse(
            model_used="mock-local-dev",
            budget_thb=budget_thb,
            room_style=room_style,
            organizing_profile=prof_key,
            organizing_profile_label=prof_label,
            room_purpose=clean_purpose,
            permanent_items=clean_permanent,
            analysis_mode=mode_norm,
            estimated_total_thb=total,
            phase2_total_thb=total_p2,
            budget_sufficiency_note=(
                "โหมดงบ 0 บาท (ทดสอบ): คัดออก 3 กอง + ย้ายของผิดห้อง + DIY กล่องในบ้านช่วยเคลียร์พื้นที่ได้ ~60-70% โดยไม่ต้องซื้อเพิ่ม"
                if is_zero_baht
                else f"โหมดทดสอบ: งบ {budget_thb:,} บาทครอบคลุมการเคลียร์พื้นที่หลัก (~70% ของห้อง) ส่วนเฟส 2 อีก ~{total_p2:,} บาทช่วยเก็บรายละเอียดส่วนที่เหลือ"
            ),
            clutter_score=76,
            flat_surface_score=45,
            summary=f"โหมดทดสอบ ({clean_purpose} • {prof_label} • งบ {budget_thb:,} บาท): เริ่มจากคัดออก 3 กอง ย้ายของผิดห้อง และเคลียร์พื้นที่แนวราบ",
            steps=[
                "คัดออก 3 กอง (เก็บใช้จริง 80% / กล่องความทรงจำ-สำรอง 20% / ปล่อยต่อ-บริจาค-ทิ้ง) เพื่อลดปริมาณของก่อนจัดเก็บ",
                "ย้ายของผิดห้องออกและเคลียร์พื้นผิวแนวราบ (พื้น/โต๊ะ) ให้โล่ง เหลือเฉพาะถาดจำกัดเขต 10-15%",
                "จัดกลุ่มของตามสไตล์ " + prof_label + " พร้อมติดป้ายชื่อหรือ QR Code รหัสกล่อง",
            ],
            out_of_place_items=audit.out_of_place_items,
            diy_zero_baht_tips=mock_diy,
            inventory_zones=audit.zones,
            extracted_items=[
                ExtractedItem(
                    name="สายชาร์จและอุปกรณ์สำนักงาน (โหมดทดสอบ)",
                    category="อุปกรณ์อิเล็กทรอนิกส์และสายไฟ",
                    suggested_room=clean_purpose if clean_purpose in rooms_list else rooms_list[0],
                    suggested_space_method="ม้วนเก็บแยกซองซิปล็อก",
                    confidence=0.91,
                )
            ],
            recommended_gear=enriched,
            phase2_gear=enriched_p2,
        )

    from google import genai

    client = genai.Client(api_key=settings.gemini_api_key)
    target_model = settings.ai_deep_vision_model if mode_norm == "deep" else settings.ai_vision_model
    image_parts = _build_room_image_parts(images_bytes, angle_labels, floorplan_bytes, clean_dims)

    if precomputed_audit is not None:
        audit = precomputed_audit
    else:
        audit, _ = audit_room_with_vision_ai(
            images_bytes, angle_labels, clean_purpose, clean_permanent, clean_dims, floorplan_bytes, mode_norm
        )
    audit_json = json.dumps(audit.model_dump(), ensure_ascii=False)

    perm_line = (
        f"ข้อจำกัด/บริบทเพิ่มเติมที่เจ้าของห้องระบุ: {clean_permanent}"
        if clean_permanent
        else "เจ้าของห้องไม่ได้ระบุข้อจำกัดพิเศษ"
    )
    dim_line = f"ขนาดห้องโดยประมาณ: {clean_dims}" if clean_dims else ""
    corr_block = (
        f"\n*** คำยืนยันและข้อมูลที่เจ้าของห้องแก้ไข/เพิ่มเติมหลังตรวจผล Pass 1 (สำคัญสูงสุด — ให้ยึดถือเป็นข้อเท็จจริงแม้กล้องจะมองไม่เห็น) ***:\n{clean_corr}\n"
        if clean_corr
        else ""
    )

    pass2_prompt = (
        "คุณคือผู้เชี่ยวชาญจัดระเบียบบ้าน (Pass 2: Capacity-Matched Plan & Gear Sizing)\n"
        f"เป้าหมายการใช้งานห้องนี้: {clean_purpose}\n"
        + (f"{dim_line}\n" if dim_line else "")
        + f"{perm_line}\n"
        f"งบประมาณที่ตั้งไว้: {budget_thb} บาท • สไตล์ที่ต้องการ: '{room_style}'\n\n"
        f"ผลการสำรวจปริมาณของจริงจาก Pass 1:\n{audit_json}\n"
        f"{corr_block}\n"
        "งานของคุณคือวางแผนจัดเก็บให้ครบทุกโซน (รวมถึงโซน/เฟอร์นิเจอร์ที่เจ้าของห้องระบุเพิ่มเติมว่าถูกบังในภาพ) โดย:\n"
        "1) clutter_score (0-100), flat_surface_score (0-100 คะแนนความโล่งของพื้น/โต๊ะ/เคาน์เตอร์ ยิ่งสูงยิ่งโล่ง), และ summary: สรุปภาพรวมปัญหาของห้องและแนวทางหลักที่สอดคล้องกับสไตล์คนอยู่ (1-2 ประโยค)\n"
        "2) steps: แผนจัดห้อง 4-6 ขั้นตอนเรียงลำดับ โดยขั้นแรกต้องเริ่มจากการคัดออก 3 กอง (เก็บ/ย้าย/ปล่อยต่อ-ทิ้ง) และย้ายของผิดห้อง ทุกขั้นตอนและอุปกรณ์ต้องระบุตำแหน่งผนัง/โซนตามผัง 2D ชัดเจน (เช่น ผนังหลังซ้าย/กลาง/ขวา, ผนังขวา, ผนังซ้าย) ให้ทั้งห้องมีแบบแผนเดียวสอดคล้องกันทุกมุม "
        "โดยยึดภาพจุดรกหลักและผัง 2D เป็นแกน ห้ามวางชั้นใหม่ทับหรือบังเฟอร์นิเจอร์ถาวร\n"
        "3) out_of_place_items: รายการของผิดห้องที่พบและควรย้ายไปห้องอื่นหรือคัดทิ้ง (0-6 รายการ)\n"
        "4) diy_zero_baht_tips: ไอเดียจัดระเบียบงบ 0 บาทที่ใช้ของที่มีในบ้านจริง (2-4 ข้อ เช่น ดัดแปลงกล่องพัสดุ/กล่องรองเท้า/ขวดพลาสติก/กฎถาด 10-15%/ทริกไม้แขวนกลับด้าน 6 เดือน)\n"
        f"5) extracted_items: รายการกลุ่มสิ่งของสำคัญที่พบใน Pass 1 เพื่อให้เจ้าของห้องติ๊กจดลงแอป (แนะนำ 8-15 รายการ ให้ครอบคลุมของส่วนใหญ่ในห้อง) โดยเลือก suggested_room จาก {rooms_list}\n"
        "6) recommended_gear (เฟส 1): " + (
            "เนื่องจากเลือกงบ 0 บาท ให้ส่ง [] เสมอ (ห้ามแนะนำซื้อของในเฟส 1)\n"
            if is_zero_baht
            else f"เลือกอุปกรณ์จัดเก็บ 3-8 รายการที่สอดคล้องกับสไตล์คนอยู่และปริมาณของจริงใน Pass 1 โดยคุมราคารวมเฟส 1 ไม่เกินงบ {budget_thb} บาท\n"
        )
        + "7) phase2_gear (เฟส 2 — ตัวเลือกเสริมเผื่ออนาคต): หากยังต้องการอุปกรณ์เพิ่มภายหลัง (0-4 รายการ) ให้ระบุไว้ที่นี่ ถ้าไม่จำเป็นให้ใส่ []\n"
        "8) budget_sufficiency_note: ประเมินตรงไปตรงมา 1-2 ประโยคว่าแผนงบนี้เคลียร์ห้องได้กี่เปอร์เซ็นต์ และควรเริ่มโซนไหนก่อน\n"
        + build_pass2_playbook_prompt(budget_thb, prof_key, clean_purpose)
        + "ตอบเป็น JSON ภาษาไทยเท่านั้น พร้อม size_hint และ search_query สั้นกระชับ"
    )
    pass2_raw, used_model = _call_vision_with_fallback(client, target_model, image_parts + [pass2_prompt], RoomAnalysisAIOutput, 0.2)
    parsed = RoomAnalysisAIOutput.model_validate(json.loads(pass2_raw or "{}"))
    enriched, total = ([], 0) if is_zero_baht else _attach_store_links_and_total(parsed.recommended_gear)
    enriched_p2, total_p2 = _attach_store_links_and_total(parsed.phase2_gear)
    merged_out_of_place = parsed.out_of_place_items or audit.out_of_place_items
    return RoomAnalysisResponse(
        model_used=used_model,
        budget_thb=budget_thb,
        room_style=room_style,
        organizing_profile=prof_key,
        organizing_profile_label=prof_label,
        room_purpose=clean_purpose,
        permanent_items=clean_permanent,
        analysis_mode=mode_norm,
        estimated_total_thb=total,
        phase2_total_thb=total_p2,
        budget_sufficiency_note=parsed.budget_sufficiency_note,
        clutter_score=parsed.clutter_score,
        flat_surface_score=parsed.flat_surface_score,
        summary=parsed.summary,
        steps=parsed.steps,
        out_of_place_items=merged_out_of_place,
        diy_zero_baht_tips=parsed.diy_zero_baht_tips,
        inventory_zones=audit.zones,
        extracted_items=parsed.extracted_items,
        recommended_gear=enriched,
        phase2_gear=enriched_p2,
    )


def synthesize_master_angle_bridge(
    client: Any,
    master_after_bytes: bytes,
    target_before_bytes: bytes,
    target_label: str,
    gear_names: list[str] | None = None,
    steps: list[str] | None = None,
    floorplan_bytes: bytes | None = None,
    floorplan_layout: str = "",
) -> str:
    """Uses fast text-output Vision AI to translate the 3D Master After design into an exact,
    camera-locked in-frame edit directive for a specific real photo angle (without sending 3D pixels to the image generator).
    """
    from google.genai import types

    gear_list = ", ".join((gear_names or [])[:8]) or "existing furniture and tidy containers"
    steps_summary = "; ".join((steps or [])[:6]) or "organize room clutter cleanly"
    parts: list[Any] = [
        "IMAGE 1 — MASTER 3D ORGANIZED DESIGN (SINGLE SOURCE OF TRUTH for where every furniture piece, suitcase, storage box, and rack belongs in the organized room):",
        types.Part.from_bytes(data=master_after_bytes, mime_type="image/jpeg"),
        f"IMAGE 2 — TARGET REAL PHOTO TO EDIT IN-PLACE ({target_label}):",
        types.Part.from_bytes(data=target_before_bytes, mime_type="image/jpeg"),
    ]
    if floorplan_bytes:
        parts.append("IMAGE 3 — 2D FLOORPLAN BLUEPRINT (for wall orientation BACK/LEFT/RIGHT/FRONT):")
        parts.append(types.Part.from_bytes(data=floorplan_bytes, mime_type="image/jpeg"))

    prompt = (
        "You are a spatial continuity director for a room-makeover image editor. "
        "Compare IMAGE 1 (Master 3D After Design) with IMAGE 2 (Target Real Before Photo"
        + (" and IMAGE 3 (2D Floorplan)" if floorplan_bytes else "")
        + "). "
        + (f"2D Floorplan layout: {floorplan_layout.strip()}. " if (floorplan_layout or "").strip() else "")
        + f"Planned storage items for the whole room: {gear_list}. Plan summary: {steps_summary}. "
        "Write a concise, strictly factual English edit brief (under 180 words) with EXACTLY 3 bullet sections so an in-place photo editor keeps IMAGE 2's exact camera viewpoint while matching IMAGE 1's exact design:\n"
        "1) CAMERA_WALL_MAP: Identify which walls of IMAGE 1 (BACK / LEFT / RIGHT / FRONT) are visible on the left, center, and right of IMAGE 2.\n"
        "2) IN_FRAME_COPY_FROM_3D: List ONLY the furniture, boxes, trays, racks, and colors/materials from IMAGE 1 that belong INSIDE IMAGE 2's camera view, with exact positions (e.g., cream lidded boxes stacked on top of the glass cabinet, wooden bench kept in front of desk, etc.).\n"
        "3) REMOVE_AND_DO_NOT_CRAM: List clutter/items visible in IMAGE 2 that IMAGE 1 moved away or removed (e.g., remove red suitcase by the door because IMAGE 1 moved suitcases to the right wall), AND explicitly name any storage item from the whole-room list that belongs on a wall OUTSIDE IMAGE 2's frame so the editor MUST NOT draw or duplicate it inside IMAGE 2."
    )
    parts.append(prompt)

    try:
        resp = client.models.generate_content(
            model=settings.ai_vision_model,
            contents=parts,
            config=types.GenerateContentConfig(temperature=0.15),
        )
        return (getattr(resp, "text", None) or "").strip()
    except Exception:
        return ""


def generate_room_makeover_image(
    before_images_bytes: bytes | list[bytes],
    steps: list[str],
    gear_names: list[str] | None = None,
    room_style: str = "มินิมอล สบายตา",
    target_index: int = 0,
    angle_labels: list[str] | None = None,
    room_purpose: str = "ห้องเก็บของ / อเนกประสงค์",
    permanent_items: str = "",
    room_dimensions: str = "",
    user_corrections: str = "",
    floorplan_bytes: bytes | None = None,
    budget_thb: int = 1500,
    organizing_profile: str = "visible_detailed",
    view_mode: str = "angle",
    master_after_bytes: bytes | None = None,
    master_after_label: str = "",
    floorplan_layout: str = "",
) -> tuple[bytes | None, str, str]:
    """Generates a realistic After visualization for the selected angle using all room angles as spatial context."""
    if not settings.gemini_api_key:
        return (
            None,
            "mock-local-dev",
            "กรุณาใส่ GEMINI_API_KEY ในไฟล์ .env เพื่อสร้างภาพจำลอง Before / After ด้วย AI",
        )

    from google import genai
    from google.genai import types

    images_list = [before_images_bytes] if isinstance(before_images_bytes, (bytes, bytearray)) else list(before_images_bytes)
    is_iso = (view_mode or "").strip().lower() == "isometric_3d" or target_index == -1
    safe_idx = 0 if is_iso else max(0, min(target_index, len(images_list) - 1))
    labels = angle_labels or [f"มุมที่ {i + 1}" for i in range(len(images_list))]
    target_label = "ภาพรวมทั้งห้อง (3D Isometric)" if is_iso else (labels[safe_idx] if safe_idx < len(labels) else f"มุมที่ {safe_idx + 1}")

    client = genai.Client(api_key=settings.gemini_api_key)
    steps_text = "; ".join(steps[:6]) if steps else "จัดเก็บของที่รกให้ลงกล่องและชั้นวางอย่างเป็นระเบียบ"
    gear_text = (
        ", ".join(gear_names[:8])
        if gear_names
        else "existing furniture and tidy containers"
    )
    directive_text = build_makeover_visual_directive(budget_thb, organizing_profile, room_purpose)

    contents: list[Any] = []
    if is_iso:
        if floorplan_bytes:
            contents.append(
                "PRIMARY GEOMETRY BLUEPRINT (2D TOP-DOWN FLOORPLAN — 100% STRICT AUTHORITY for room width-to-length ratio, "
                "exact wall orientation BACK/LEFT/RIGHT/FRONT, exact count & position of doors/windows, and exact furniture placement):"
            )
            contents.append(types.Part.from_bytes(data=floorplan_bytes, mime_type="image/jpeg"))
        contents.append(
            f"VISUAL APPEARANCE & MATERIAL REFERENCES ({len(images_list)} room photo(s)) — extract ONLY real floor tile texture, "
            "wall paint color, furniture materials/shapes, and clutter items from these photos; DO NOT override the 2D floorplan's room proportions or door count/positions:"
        )
        for idx, img_b in enumerate(images_list):
            lbl = labels[idx] if idx < len(labels) else f"มุมที่ {idx + 1}"
            contents.append(f"Material/appearance photo ({lbl}):")
            contents.append(types.Part.from_bytes(data=img_b, mime_type="image/jpeg"))
    else:
        # Strict Single-Image In-Place Edit: send ONLY the target angle photo so competing viewpoints/aspect ratios cannot rotate the camera.
        contents.append(
            f"TARGET PHOTO TO EDIT IN-PLACE ({target_label}): Edit ONLY this exact photo below while keeping its exact aspect ratio, door frame, walls, and camera viewpoint 100% unchanged:"
        )
        contents.append(types.Part.from_bytes(data=images_list[safe_idx], mime_type="image/jpeg"))

    master_ref_clause = ""
    bridge_directive = ""
    if master_after_bytes:
        if is_iso:
            contents.append(
                f"MASTER AFTER DESIGN REFERENCE (from '{master_after_label or 'previous angle'}' — for visual styling consistency ONLY):"
            )
            contents.append(types.Part.from_bytes(data=master_after_bytes, mime_type="image/jpeg"))
            master_ref_clause = (
                "MASTER CONSISTENCY LOCK: Match the same storage shelf style, box colors, and basket materials shown in the MASTER AFTER DESIGN REFERENCE. "
            )
        else:
            # v4.4.0 Master 3D -> Angle Sync Bridge: translate the 3D Master Design into an exact text directive
            # for this angle while keeping ONLY 1 input image in `contents` so camera geometry stays 100% locked.
            bridge_directive = synthesize_master_angle_bridge(
                client=client,
                master_after_bytes=master_after_bytes,
                target_before_bytes=images_list[safe_idx],
                target_label=target_label,
                gear_names=gear_names,
                steps=steps,
                floorplan_bytes=floorplan_bytes,
                floorplan_layout=floorplan_layout,
            )
            if bridge_directive:
                master_ref_clause = (
                    f"MASTER 3D DESIGN SYNC DIRECTIVE (STRICTLY OBEY SO THIS ANGLE MATCHES THE 3D OVERVIEW DESIGN — "
                    f"ONLY render items that belong in this frame and NEVER cram out-of-frame items here): {bridge_directive} "
                )

    fp_layout_clause = (
        f"VERIFIED 2D FLOORPLAN COORDINATES (STRICTLY OBEY EVERY WALL & POSITION): {floorplan_layout.strip()} "
        if (floorplan_layout or "").strip()
        else ""
    )
    if is_iso:
        prompt = (
            "Create a single photorealistic 3D architectural cutaway / isometric dollhouse overview of this ENTIRE organized room ('After' makeover) "
            "viewed from an elevated 45-degree corner angle looking from FRONT-RIGHT toward the BACK-LEFT corner. "
            "STRICT WALL-TO-BLUEPRINT MAPPING: "
            "1) Keep the room rectangle's exact width-to-length proportion and open floor space ratio strictly matching the 2D floorplan (and room dimensions if given); do NOT compress or shorten the open front floor area. "
            "2) Top edge of 2D plan = BACK solid wall (upper-right wall in isometric view). Left edge of 2D plan = LEFT solid wall (upper-left wall in isometric view). "
            "3) Bottom edge (FRONT) and Right edge (RIGHT WALL) = cleanly cut away (or low knee-wall along RIGHT WALL so right-wall furniture sits cleanly against it without blocking the view). "
            "4) STRAIGHT RECTANGULAR WALLS & EXACT DOOR LOCK: Keep all 4 walls straight (never add weird wall notches or recesses). Draw ONLY the exact number and exact wall position of door(s)/window(s) shown on the 2D floorplan — NEVER duplicate doors or invent a second door. "
            "5) Use the real photos ONLY for floor tiles, wall paint, furniture look, and real possessions — NEVER let photo perspective override the 2D floorplan layout. "
            "6) MUST-KEEP LARGE REAL ITEMS & EXACT FURNITURE COUNT LOCK: NEVER erase or delete large real possessions visible in the photos — specifically keep ALL suitcases/luggage (exact count & colors, neatly lined up side-by-side against a wall or beside the cabinet), printers, fans, large appliances, and existing cabinets/desks/benches. Keep the EXACT count of each furniture piece from the 2D floorplan (NEVER invent a second tall glass cabinet or random office chairs). "
            + fp_layout_clause
            + f"Storage items/plan to place logically across the room: {gear_text}. "
            f"Room purpose: '{room_purpose}'. "
            + (f"Room dimensions: {room_dimensions}. " if room_dimensions.strip() else "")
            + (f"MUST KEEP these permanent/hidden items/furniture in their true positions: {permanent_items}. " if permanent_items.strip() else "")
            + (f"Owner's verified spatial corrections (MUST RESPECT): {user_corrections}. " if user_corrections.strip() else "")
            + master_ref_clause
            + f"Style: '{room_style}'. Organizing directive: {directive_text} "
            + f"Whole-room organizing plan: {steps_text}. "
            "Clean white/light neutral outer background around the 3D room cutaway. "
            "Do NOT draw any text, numbers, arrows, dimension lines, or labels onto the image. "
            "Photorealistic architectural visualization, natural daylight, achievable in real life."
        )
    else:
        prompt = (
            f"Create a realistic 'After' organization makeover of the TARGET ANGLE TO EDIT ({target_label}) photo. "
            "CRITICAL: Keep the EXACT same camera angle, room structure, walls, windows, doors, floor tiles, lighting, "
            "and main furniture in the exact same positions as the TARGET photo. Do NOT renovate or replace walls/furniture. "
            + (
                "STRICTLY follow the MASTER 3D DESIGN SYNC DIRECTIVE below for which storage items appear in this frame vs. belong out of frame (do NOT force every whole-room storage item into this single angle). "
                if bridge_directive
                else f"Organize clutter logically and place ONLY the storage items that naturally fit visible spots in this angle (do NOT cram out-of-frame items): {gear_text}. "
            )
            + fp_layout_clause
            + "STRICT IN-PLACE PIXEL-GEOMETRY CAMERA LOCK: Perform an IN-PLACE edit of the TARGET ANGLE photo. Preserve the EXACT foreground door/window frame, wall perspective lines, vanishing point, ceiling/floor boundaries, and which wall is on the left vs straight ahead vs right. If the TARGET photo looks sideways through a doorway from the left wall toward the far right wall, keep the back wall strictly on the LEFT side and the far wall straight ahead — NEVER rotate the room to face the back wall! "
            "EXACT FURNITURE COUNT & LARGE ITEMS LOCK: Keep the EXACT count of existing cabinets, desks, benches, suitcases, and printers visible in the room — NEVER invent extra tall glass cabinets, NEVER add unrequested office chairs, and NEVER erase large real items like suitcases or printers (park them neatly against the wall or bench instead). "
            f"Room purpose: '{room_purpose}'. "
            + (f"Room dimensions: {room_dimensions}. " if room_dimensions.strip() else "")
            + (f"MUST KEEP these permanent/hidden items/furniture in their real depth positions (do not push foreground furniture flush against the back wall if a table/item exists behind it): {permanent_items}. " if permanent_items.strip() else "")
            + (f"Owner's verified spatial corrections (MUST RESPECT): {user_corrections}. " if user_corrections.strip() else "")
            + master_ref_clause
            + f"Style: '{room_style}'. Organizing directive: {directive_text} "
            + f"Cross-angle organizing plan: {steps_text}. "
            "Do NOT draw any text, numbers, arrows, or labels onto the photo itself. "
            "Photorealistic, natural lighting, achievable in real life."
        )
    contents.append(prompt)

    try:
        resp = client.models.generate_content(
            model=settings.ai_image_model,
            contents=contents,
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE", "TEXT"],
            ),
        )
    except Exception as exc:
        return (
            None,
            settings.ai_image_model,
            f"โมเดลสร้างภาพ ({settings.ai_image_model}) ยังไม่พร้อมใช้งานบนคีย์นี้ ({exc}). "
            "คุณสามารถเปลี่ยนชื่อโมเดลได้ใน .env ที่ตัวแปร AI_IMAGE_MODEL",
        )

    for cand in getattr(resp, "candidates", None) or []:
        content = getattr(cand, "content", None)
        for part in getattr(content, "parts", None) or []:
            inline = getattr(part, "inline_data", None)
            if inline and getattr(inline, "data", None):
                return inline.data, settings.ai_image_model, "สร้างภาพจำลองแนวทางจัดเก็บเรียบร้อยแล้ว"

    return (
        None,
        settings.ai_image_model,
        "โมเดลไม่ได้ส่งกลับไฟล์ภาพในรอบนี้ กรุณาลองใหม่อีกครั้งหรือตรวจสอบ AI_IMAGE_MODEL ใน .env",
    )


def locate_gear_on_after_image(
    after_image_bytes: bytes,
    gear_names: list[str],
) -> list[GearPin]:
    """Uses fast Vision AI to pinpoint (x_pct, y_pct) coordinates for each recommended gear item on the After photo."""
    if not gear_names or not settings.gemini_api_key:
        return []

    from google import genai
    from google.genai import types

    numbered = "\n".join(f"{i + 1}. {name}" for i, name in enumerate(gear_names[:6]))
    prompt = (
        "ดูภาพห้อง 'After' หลังจัดเก็บนี้ แล้วระบุตำแหน่งที่วางของอุปกรณ์จัดเก็บแต่ละชิ้นด้านล่าง "
        "โดยให้คืนค่าเป็น JSON Array ตามลำดับ index (1, 2, 3, ...):\n"
        f"{numbered}\n\n"
        "คำอธิบายฟิลด์:\n"
        "- index: หมายเลขลำดับของอุปกรณ์ (1..N)\n"
        "- name: ชื่ออุปกรณ์ตามรายการด้านบน\n"
        "- x_pct: ตำแหน่งแนวนอนเป็นเปอร์เซ็นต์จากขอบซ้ายของตัวภาพ (5 ถึง 95)\n"
        "- y_pct: ตำแหน่งแนวตั้งเป็นเปอร์เซ็นต์จากขอบบนของตัวภาพ (5 ถึง 95)\n"
        "- placement_note: คำอธิบายสั้นๆ ภาษาไทยว่าวางไว้ตรงไหน (เช่น 'วางใต้โต๊ะด้านขวา', 'วางบนโต๊ะมุมซ้าย', 'วางบนชั้นวางหนังสือชั้นล่าง')\n"
        "กฎสำคัญมาก: ให้ปักหมุดเฉพาะอุปกรณ์ที่มองเห็นปรากฏอยู่ในภาพ After นี้จริงๆ เท่านั้น โดยคงเลข index เดิม (1..N) ตามรายการด้านบน "
        "หากอุปกรณ์ชิ้นใดไม่ได้อยู่ในมุมกล้องของภาพนี้ (เช่น อยู่อีกผนังที่นอกเฟรม) ให้ข้ามรายการนั้นไปเลย ห้ามเดาหรือปักมั่วเด็ดขาด"
    )

    try:
        client = genai.Client(api_key=settings.gemini_api_key)
        resp = client.models.generate_content(
            model=settings.ai_vision_model,
            contents=[
                types.Part.from_bytes(data=after_image_bytes, mime_type="image/jpeg"),
                prompt,
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=list[GearPin],
                temperature=0.1,
            ),
        )
        return [GearPin.model_validate(item) for item in json.loads(resp.text or "[]")]
    except Exception:
        return []


def suggest_item_placement(
    item_name: str = "",
    image_bytes: bytes | None = None,
    available_rooms: list[str] | None = None,
    existing_spots: list[dict[str, Any]] | None = None,
) -> PlacementAdviceResponse:
    """Phase 3 Smart Placement Advisor: suggests the best existing box/spot in the house for a new item."""
    rooms_list = available_rooms or ["ห้องนอน", "ห้องทำงาน", "ห้องนั่งเล่น", "ห้องครัว", "ห้องเก็บของ"]
    spots = existing_spots or []

    if not settings.gemini_api_key:
        first_spot = spots[0] if spots else {"room": rooms_list[0], "spot": "ลิ้นชักโต๊ะ ชั้น 2", "box_code": "A-01"}
        return PlacementAdviceResponse(
            model_used="mock-local-dev",
            detected_item_name=item_name.strip() or "สิ่งของชิ้นใหม่ (โหมดทดสอบ)",
            category="ของใช้ทั่วไป",
            recommended_room=first_spot["room"],
            recommended_spot=first_spot["spot"],
            recommended_box_code=first_spot.get("box_code", ""),
            is_existing_box=bool(first_spot.get("box_code")),
            reason=f"โหมดทดสอบ: แนะนำเก็บรวมไว้ที่ {first_spot['room']} › {first_spot['spot']} เพื่อให้หาง่ายเป็นหมวดหมู่เดียว",
            space_tip="วางแนวตั้งหรือใส่ซองซิปล็อกก่อนเก็บลงกล่อง",
            alternatives=[
                PlacementAlternative(
                    room=rooms_list[-1],
                    spot="ชั้นวางสำรอง",
                    box_code="",
                    reason="ทางเลือกสำรองหากกล่องหลักเต็มแล้ว",
                )
            ],
        )

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.gemini_api_key)
    spots_json = json.dumps(spots[:25], ensure_ascii=False)
    item_hint = f"ผู้ใช้ระบุชื่อสิ่งของว่า: '{item_name.strip()}'" if item_name.strip() else "ผู้ใช้แนบภาพสิ่งของใหม่มาให้วิเคราะห์"
    prompt = (
        f"คุณคือผู้ช่วยจัดระเบียบบ้านอัจฉริยะ (Smart Placement Advisor) {item_hint}\n"
        f"รายชื่อห้องที่มีในบ้าน: {rooms_list}\n"
        f"รายการกล่องและจุดเก็บที่มีอยู่จริงในบ้านตอนนี้ (JSON): {spots_json}\n\n"
        "งานของคุณ: วิเคราะห์ว่าสิ่งของชิ้นนี้ควรเก็บไว้ที่ไหนดีที่สุดในบ้าน โดย:\n"
        "1) ถ้ามีกล่องหรือจุดเก็บเดิมในรายการด้านบนที่เก็บของประเภทเดียวกันหรือใช้งานร่วมกันอยู่แล้ว ให้แนะนำจุดเดิมนั้นและระบุ is_existing_box=true พร้อม recommended_box_code ตรงตามที่มีอยู่\n"
        "2) ถ้ายังไม่มีกล่องที่เหมาะ ให้เลือกห้องจากรายชื่อห้องที่มี แนะนำจุดเก็บที่เหมาะสม (is_existing_box=false) และเสนอชื่อจุดเก็บที่ชัดเจน\n"
        "3) ให้เหตุผลภาษาไทยที่สั้นกระชับ ชัดเจน และเสนอทางเลือกสำรอง 1-2 จุดใน alternatives\n"
        "ตอบเป็น JSON ภาษาไทยเท่านั้น"
    )
    contents: list[Any] = []
    if image_bytes:
        contents.append(types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"))
    contents.append(prompt)

    resp = client.models.generate_content(
        model=settings.ai_vision_model,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=PlacementAdviceAI,
            temperature=0.2,
        ),
    )
    parsed = PlacementAdviceAI.model_validate(json.loads(resp.text or "{}"))
    return PlacementAdviceResponse(model_used=settings.ai_vision_model, **parsed.model_dump())


def semantic_search_items(
    query: str,
    catalog_items: list[dict[str, Any]],
) -> SemanticSearchResult:
    """Phase 3 Semantic Search: understands natural-language Thai queries and matches against household inventory."""
    clean_q = query.strip()
    if not clean_q or not catalog_items:
        return SemanticSearchResult(model_used="none", matches=[])

    if not settings.gemini_api_key:
        tokens = [t.lower() for t in clean_q.split() if len(t) >= 2]
        matches: list[SemanticMatch] = []
        for it in catalog_items:
            hay = f"{it.get('name','')} {it.get('category','')} {it.get('room','')} {it.get('spot','')} {it.get('code','')} {it.get('tip','')}".lower()
            hit = sum(1 for t in tokens if t in hay)
            if hit > 0:
                matches.append(
                    SemanticMatch(
                        id=it["id"],
                        relevance_score=min(1.0, 0.5 + 0.2 * hit),
                        match_reason="โหมดทดสอบ: พบคำใกล้เคียงในชื่อหรือหมวดหมู่ของสิ่งของ",
                    )
                )
        matches.sort(key=lambda m: m.relevance_score, reverse=True)
        return SemanticSearchResult(model_used="mock-local-dev", matches=matches[:10])

    from google import genai
    from google.genai import types

    compact_catalog = [
        {
            "id": it["id"],
            "name": it.get("name", ""),
            "category": it.get("category", ""),
            "room": it.get("room", ""),
            "spot": it.get("spot", ""),
            "code": it.get("code", ""),
        }
        for it in catalog_items[:250]
    ]
    prompt = (
        f"ผู้ใช้กำลังค้นหาสิ่งของในบ้านด้วยคำค้นภาษาธรรมชาติว่า: \"{clean_q}\"\n"
        f"รายการสิ่งของทั้งหมดในบ้าน (JSON): {json.dumps(compact_catalog, ensure_ascii=False)}\n\n"
        "ให้เลือกรายการที่เกี่ยวข้องตามความหมาย การใช้งานจริง คำพ้องความหมาย หรือสถานการณ์การใช้งาน "
        "(เช่น ค้นหา 'หัวแปลงปลั๊กไปญี่ปุ่น' ให้จับคู่กับ 'อแดปเตอร์/สายชาร์จ' หรือค้นหา 'ทำกับข้าว' ให้จับคู่กับ 'กระทะ/เครื่องครัว') "
        "คืนค่าเป็น JSON Array เฉพาะรายการที่เกี่ยวข้องจริง (สูงสุด 10 รายการ เรียงจากเกี่ยวข้องมากไปน้อย) "
        "โดยใส่ id ให้ตรงกับในรายการเป๊ะๆ พร้อม relevance_score (0.3-1.0) และ match_reason ภาษาไทยสั้นๆ 1 ประโยค "
        "หากไม่มีรายการใดเกี่ยวข้องเลยให้คืนค่า []"
    )
    client = genai.Client(api_key=settings.gemini_api_key)
    resp = client.models.generate_content(
        model=settings.ai_vision_model,
        contents=[prompt],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=list[SemanticMatch],
            temperature=0.1,
        ),
    )
    parsed = [SemanticMatch.model_validate(m) for m in json.loads(resp.text or "[]")]
    parsed.sort(key=lambda m: m.relevance_score, reverse=True)
    return SemanticSearchResult(model_used=settings.ai_vision_model, matches=parsed[:10])
