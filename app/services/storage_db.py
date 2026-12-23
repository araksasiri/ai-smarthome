from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import uuid
from typing import Any

from app.core.config import settings

DATA_DIR = Path("data")
UPLOADS_DIR = DATA_DIR / "uploads"
LOCAL_DB_FILE = DATA_DIR / "local_items.json"
LOCAL_ROOMS_FILE = DATA_DIR / "local_rooms.json"
LOCAL_ANALYSES_FILE = DATA_DIR / "local_analyses.json"
LOCAL_QUOTA_FILE = DATA_DIR / "local_ai_usage.json"
BANGKOK_TZ = timezone(timedelta(hours=7))

DEFAULT_ROOMS = ["ห้องนอน", "ห้องทำงาน", "ห้องนั่งเล่น", "ห้องครัว", "ห้องเก็บของ"]

SEED_ITEMS = [
    {
        "id": "seed-1",
        "name": "สายชาร์จ USB-C & หัวชาร์จสำรอง",
        "category": "อุปกรณ์อิเล็กทรอนิกส์และสายไฟ",
        "room": "ห้องทำงาน",
        "spot": "ลิ้นชักโต๊ะ ชั้น 2",
        "code": "A-01",
        "tip": "ม้วนรัดสายแยกซองซิปล็อกเพื่อไม่ให้พันกัน",
        "image_url": "",
        "deleted_at": None,
    },
    {
        "id": "seed-2",
        "name": "แฟ้มคู่มือเครื่องใช้ไฟฟ้าและใบประกัน",
        "category": "เอกสารและเครื่องเขียน",
        "room": "ห้องนั่งเล่น",
        "spot": "ตู้ทีวีบานล่าง",
        "code": "B-02",
        "tip": "วางแฟ้มแนวตั้งเพื่อหยิบง่ายโดยไม่ต้องรื้อกอง",
        "image_url": "",
        "deleted_at": None,
    },
    {
        "id": "seed-3",
        "name": "กระทะเคลือบเทฟลอน 24 ซม.",
        "category": "เครื่องครัวและภาชนะ",
        "room": "ห้องครัว",
        "spot": "ตะแกรงใต้เตาแก๊ส",
        "code": "K-01",
        "tip": "เสียบคว่ำแนวตั้งช่วยถนอมผิวกระทะและประหยัดที่",
        "image_url": "",
        "deleted_at": None,
    },
]


class InventoryStore:
    def __init__(self) -> None:
        self.use_supabase = bool(
            settings.supabase_url
            and settings.supabase_service_role_key
            and settings.default_household_id
        )
        self._client = None
        if self.use_supabase:
            from supabase import create_client
            self._client = create_client(settings.supabase_url, settings.supabase_service_role_key)
        else:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
            if not LOCAL_DB_FILE.exists():
                LOCAL_DB_FILE.write_text(json.dumps(SEED_ITEMS, ensure_ascii=False, indent=2), encoding="utf-8")
            if not LOCAL_ROOMS_FILE.exists():
                LOCAL_ROOMS_FILE.write_text(json.dumps(DEFAULT_ROOMS, ensure_ascii=False, indent=2), encoding="utf-8")
            if not LOCAL_ANALYSES_FILE.exists():
                LOCAL_ANALYSES_FILE.write_text("[]", encoding="utf-8")

    def _today_bkk(self) -> date:
        return datetime.now(BANGKOK_TZ).date()

    def _compute_lifecycle(self, expires_at: str | None, last_used_at: str | None, created_at: str | None = None) -> dict[str, Any]:
        today = self._today_bkk()
        exp_str = (expires_at or "").strip()[:10]
        days_until_expiry: int | None = None
        if exp_str:
            try:
                exp_date = date.fromisoformat(exp_str)
                days_until_expiry = (exp_date - today).days
            except ValueError:
                exp_str = ""

        ref_ts = (last_used_at or created_at or "").strip()
        days_unused = 0
        if ref_ts:
            try:
                dt = datetime.fromisoformat(ref_ts.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                days_unused = max(0, (datetime.now(timezone.utc) - dt).days)
            except ValueError:
                days_unused = 0

        return {
            "expires_at": exp_str,
            "last_used_at": ref_ts,
            "days_until_expiry": days_until_expiry,
            "days_unused": days_unused,
        }

    def _hid(self, household_id: str = "") -> str:
        return household_id or settings.default_household_id or "local-default-house"

    def _read_json(self, path: Path, default: Any) -> Any:
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf-8"))

    def _write_json(self, path: Path, data: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def save_image(self, clean_jpeg: bytes, folder: str = "items", household_id: str = "") -> tuple[str, str]:
        """Saves sanitized JPEG to Supabase Private Bucket (returning path + signed URL) or local disk."""
        filename = f"{uuid.uuid4().hex}.jpg"
        if self.use_supabase and self._client is not None:
            storage_path = f"{self._hid(household_id)}/{folder}/{filename}"
            self._client.storage.from_(settings.supabase_storage_bucket).upload(
                storage_path, clean_jpeg, {"content-type": "image/jpeg"}
            )
            signed = self._client.storage.from_(settings.supabase_storage_bucket).create_signed_url(
                storage_path, 3600
            )
            return storage_path, signed.get("signedURL", "")

        local_path = UPLOADS_DIR / filename
        local_path.write_bytes(clean_jpeg)
        return f"local/{filename}", f"/uploads/{filename}"

    def _sign_url(self, image_path: str | None) -> str:
        if not image_path:
            return ""
        if image_path.startswith("local/"):
            return f"/uploads/{image_path.split('/', 1)[1]}"
        if self.use_supabase and self._client is not None:
            try:
                signed = self._client.storage.from_(settings.supabase_storage_bucket).create_signed_url(
                    image_path, 3600
                )
                return signed.get("signedURL", "")
            except Exception:
                return ""
        return ""

    def _sign_urls_batch(self, paths: list[str]) -> dict[str, str]:
        """Batch-signs Supabase Storage paths in a single HTTP request (eliminates N+1 calls)."""
        url_map: dict[str, str] = {}
        remote_paths: list[str] = []
        for p in paths:
            if not p:
                continue
            if p.startswith("local/"):
                url_map[p] = f"/uploads/{p.split('/', 1)[1]}"
            elif p not in url_map:
                remote_paths.append(p)

        if not remote_paths or not (self.use_supabase and self._client is not None):
            return url_map

        unique_remote = list(dict.fromkeys(remote_paths))
        try:
            signed_list = self._client.storage.from_(settings.supabase_storage_bucket).create_signed_urls(
                unique_remote, 3600
            )
            for entry in signed_list or []:
                path_key = entry.get("path")
                signed_url = entry.get("signedURL") or entry.get("signedUrl") or ""
                if path_key and signed_url:
                    url_map[path_key] = signed_url
        except Exception:
            for p in unique_remote:
                url_map[p] = self._sign_url(p)
        return url_map

    # ---------- Custom Rooms ----------
    def list_rooms(self, household_id: str = "") -> list[str]:
        if self.use_supabase and self._client is not None:
            rows = (
                self._client.table("rooms")
                .select("name")
                .eq("household_id", self._hid(household_id))
                .order("sort_order")
                .order("created_at")
                .execute()
                .data
                or []
            )
            existing = [r["name"] for r in rows if r.get("name")]
            merged = list(dict.fromkeys(DEFAULT_ROOMS + existing))
            return merged
        saved = self._read_json(LOCAL_ROOMS_FILE, DEFAULT_ROOMS)
        return list(dict.fromkeys(DEFAULT_ROOMS + saved))

    def create_room(self, name: str, household_id: str = "") -> str:
        clean = name.strip()
        if not clean:
            raise ValueError("กรุณาระบุชื่อห้อง")
        if self.use_supabase and self._client is not None:
            hid = self._hid(household_id)
            found = (
                self._client.table("rooms")
                .select("id,name")
                .eq("household_id", hid)
                .eq("name", clean)
                .limit(1)
                .execute()
                .data
            )
            if not found:
                self._client.table("rooms").insert({"household_id": hid, "name": clean}).execute()
            return clean

        rooms = self.list_rooms()
        if clean not in rooms:
            rooms.append(clean)
            self._write_json(LOCAL_ROOMS_FILE, rooms)
        return clean

    # ---------- Items CRUD & Phase 3 Smart Helpers ----------
    def _list_raw_items(self, room: str = "", household_id: str = "") -> list[dict[str, Any]]:
        """Fetches active items without signing URLs (fast for Smart Placement & Semantic Search)."""
        if self.use_supabase and self._client is not None:
            rows = (
                self._client.table("items")
                .select("id,name,category,space_method,note,image_path,expires_at,last_used_at,created_at,rooms(name),zones(name),containers(name,short_code)")
                .eq("household_id", self._hid(household_id))
                .is_("deleted_at", "null")
                .order("created_at", desc=True)
                .execute()
                .data
                or []
            )
            out: list[dict[str, Any]] = []
            for r in rows:
                room_name = (r.get("rooms") or {}).get("name") or "ไม่ระบุห้อง"
                zone_name = (r.get("zones") or {}).get("name") or ""
                cont = r.get("containers") or {}
                spot = cont.get("name") or zone_name or r.get("note") or "-"
                code = cont.get("short_code") or ""
                if room and room_name != room:
                    continue
                lc = self._compute_lifecycle(r.get("expires_at"), r.get("last_used_at"), r.get("created_at"))
                out.append({
                    "id": r["id"],
                    "name": r["name"],
                    "category": r.get("category") or "ของใช้ทั่วไป",
                    "room": room_name,
                    "spot": spot,
                    "code": code,
                    "tip": r.get("space_method") or "วางแนวตั้งหรือใส่กล่องมีป้ายชื่อ",
                    "image_path": r.get("image_path") or "",
                    "image_url": "",
                    **lc,
                })
            return out

        items = [i for i in self._read_json(LOCAL_DB_FILE, SEED_ITEMS) if not i.get("deleted_at")]
        if room:
            items = [i for i in items if i.get("room") == room]
        enriched = []
        for it in items:
            lc = self._compute_lifecycle(it.get("expires_at"), it.get("last_used_at"), it.get("created_at"))
            enriched.append({**it, **lc})
        return enriched

    def list_items(self, q: str = "", room: str = "", household_id: str = "") -> list[dict[str, Any]]:
        raw_items = self._list_raw_items(room=room, household_id=household_id)
        if q:
            ql = q.lower()
            raw_items = [
                i for i in raw_items
                if ql in f"{i.get('name','')} {i.get('category','')} {i.get('room','')} {i.get('spot','')} {i.get('code','')}".lower()
            ]
        if self.use_supabase and self._client is not None:
            signed_map = self._sign_urls_batch([i.get("image_path") or "" for i in raw_items])
            return [
                {
                    "id": i["id"],
                    "name": i["name"],
                    "category": i["category"],
                    "room": i["room"],
                    "spot": i["spot"],
                    "code": i["code"],
                    "tip": i["tip"],
                    "image_url": signed_map.get(i.get("image_path") or "", ""),
                    "expires_at": i.get("expires_at", ""),
                    "last_used_at": i.get("last_used_at", ""),
                    "days_until_expiry": i.get("days_until_expiry"),
                    "days_unused": i.get("days_unused", 0),
                }
                for i in raw_items
            ]
        return raw_items

    def hydrate_items_by_ids(self, ordered_ids: list[str], room: str = "", household_id: str = "") -> list[dict[str, Any]]:
        """Returns full item dicts (with batch-signed URLs) in the exact order of ordered_ids."""
        if not ordered_ids:
            return []
        raw_map = {i["id"]: i for i in self._list_raw_items(room=room, household_id=household_id)}
        picked = [raw_map[iid] for iid in ordered_ids if iid in raw_map]
        if self.use_supabase and self._client is not None:
            signed_map = self._sign_urls_batch([i.get("image_path") or "" for i in picked])
            return [
                {
                    "id": i["id"],
                    "name": i["name"],
                    "category": i["category"],
                    "room": i["room"],
                    "spot": i["spot"],
                    "code": i["code"],
                    "tip": i["tip"],
                    "image_url": signed_map.get(i.get("image_path") or "", ""),
                    "expires_at": i.get("expires_at", ""),
                    "last_used_at": i.get("last_used_at", ""),
                    "days_until_expiry": i.get("days_until_expiry"),
                    "days_unused": i.get("days_unused", 0),
                }
                for i in picked
            ]
        return picked

    def list_storage_summary(self, household_id: str = "") -> list[dict[str, Any]]:
        """Aggregates existing boxes/spots with sample items for Phase 3 Smart Placement Advisor."""
        raw_items = self._list_raw_items(household_id=household_id)
        grouped: dict[tuple[str, str, str], dict[str, Any]] = {}
        for it in raw_items:
            key = (it.get("room", ""), it.get("spot", ""), (it.get("code") or "").upper())
            if key not in grouped:
                grouped[key] = {
                    "room": key[0],
                    "spot": key[1],
                    "box_code": key[2],
                    "item_count": 0,
                    "categories": [],
                    "sample_items": [],
                }
            entry = grouped[key]
            entry["item_count"] += 1
            cat = it.get("category") or ""
            if cat and cat not in entry["categories"] and len(entry["categories"]) < 3:
                entry["categories"].append(cat)
            if len(entry["sample_items"]) < 5:
                entry["sample_items"].append(it.get("name", ""))
        # Prioritize containers that have a short_code first, then by item_count desc
        return sorted(
            grouped.values(),
            key=lambda x: (0 if x["box_code"] else 1, -x["item_count"]),
        )[:30]

    def _get_or_create_location_ids(self, room_name: str, spot_name: str, short_code: str, household_id: str = "") -> tuple[str, str, str]:
        hid = self._hid(household_id)
        c = self._client
        rooms = c.table("rooms").select("id").eq("household_id", hid).eq("name", room_name).limit(1).execute().data
        room_id = rooms[0]["id"] if rooms else c.table("rooms").insert({"household_id": hid, "name": room_name}).execute().data[0]["id"]
        zones = c.table("zones").select("id").eq("household_id", hid).eq("room_id", room_id).eq("name", spot_name).limit(1).execute().data
        zone_id = zones[0]["id"] if zones else c.table("zones").insert({"household_id": hid, "room_id": room_id, "name": spot_name}).execute().data[0]["id"]
        code_val = short_code.strip().upper() or None
        if code_val:
            conts = c.table("containers").select("id").eq("household_id", hid).eq("short_code", code_val).limit(1).execute().data
        else:
            conts = c.table("containers").select("id").eq("household_id", hid).eq("zone_id", zone_id).eq("name", spot_name).limit(1).execute().data
        if conts:
            cont_id = conts[0]["id"]
        else:
            cont_id = c.table("containers").insert({
                "household_id": hid, "zone_id": zone_id, "name": spot_name, "short_code": code_val
            }).execute().data[0]["id"]
        return room_id, zone_id, cont_id

    def create_item(self, payload: dict[str, Any], household_id: str = "") -> dict[str, Any]:
        hid = self._hid(household_id)
        if self.use_supabase and self._client is not None:
            room_id, zone_id, cont_id = self._get_or_create_location_ids(
                payload["room"], payload["spot"], payload.get("code", ""), household_id=hid
            )
            inserted = self._client.table("items").insert({
                "household_id": hid,
                "room_id": room_id,
                "zone_id": zone_id,
                "container_id": cont_id,
                "name": payload["name"],
                "category": payload.get("category") or "ของใช้ทั่วไป",
                "space_method": payload.get("tip") or "วางแนวตั้งหรือใส่กล่องมีป้ายชื่อ",
                "image_path": payload.get("image_path") or None,
                "expires_at": (payload.get("expires_at") or "").strip()[:10] or None,
                "last_used_at": datetime.now(timezone.utc).isoformat(),
            }).execute().data[0]
            lc = self._compute_lifecycle(inserted.get("expires_at"), inserted.get("last_used_at"), inserted.get("created_at"))
            return {
                "id": inserted["id"],
                "name": inserted["name"],
                "category": inserted["category"],
                "room": payload["room"],
                "spot": payload["spot"],
                "code": (payload.get("code") or "").upper(),
                "tip": inserted["space_method"],
                "image_url": self._sign_url(inserted.get("image_path")),
                **lc,
            }

        items = self._read_json(LOCAL_DB_FILE, SEED_ITEMS)
        new_item = {
            "id": uuid.uuid4().hex[:10],
            "name": payload["name"],
            "category": payload.get("category") or "ของใช้ทั่วไป",
            "room": payload["room"],
            "spot": payload["spot"],
            "code": (payload.get("code") or "").upper(),
            "tip": payload.get("tip") or "วางแนวตั้งหรือใส่กล่องมีป้ายชื่อ",
            "image_url": payload.get("image_url") or "",
            "expires_at": (payload.get("expires_at") or "").strip()[:10],
            "last_used_at": datetime.now(timezone.utc).isoformat(),
            "deleted_at": None,
        }
        items.insert(0, new_item)
        self._write_json(LOCAL_DB_FILE, items)
        return new_item

    def update_item(self, item_id: str, payload: dict[str, Any], household_id: str = "") -> dict[str, Any] | None:
        hid = self._hid(household_id)
        if self.use_supabase and self._client is not None:
            room_id, zone_id, cont_id = self._get_or_create_location_ids(
                payload["room"], payload["spot"], payload.get("code", ""), household_id=hid
            )
            update_data = {
                "name": payload["name"],
                "room_id": room_id,
                "zone_id": zone_id,
                "container_id": cont_id,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            if payload.get("image_path"):
                update_data["image_path"] = payload["image_path"]
            if "expires_at" in payload:
                update_data["expires_at"] = (payload.get("expires_at") or "").strip()[:10] or None
            rows = (
                self._client.table("items")
                .update(update_data)
                .eq("id", item_id)
                .eq("household_id", hid)
                .execute()
                .data
            )
            if not rows:
                return None
            return {
                "id": item_id,
                "name": payload["name"],
                "room": payload["room"],
                "spot": payload["spot"],
                "code": (payload.get("code") or "").upper(),
                "tip": rows[0].get("space_method") or "",
                "image_url": self._sign_url(rows[0].get("image_path")),
                **self._compute_lifecycle(rows[0].get("expires_at"), rows[0].get("last_used_at"), rows[0].get("created_at")),
            }

        items = self._read_json(LOCAL_DB_FILE, SEED_ITEMS)
        for it in items:
            if it["id"] == item_id:
                it["name"] = payload["name"]
                it["room"] = payload["room"]
                it["spot"] = payload["spot"]
                it["code"] = (payload.get("code") or "").upper()
                if payload.get("image_url"):
                    it["image_url"] = payload["image_url"]
                if "expires_at" in payload:
                    it["expires_at"] = (payload.get("expires_at") or "").strip()[:10]
                self._write_json(LOCAL_DB_FILE, items)
                return it
        return None

    def soft_delete_item(self, item_id: str, household_id: str = "") -> bool:
        now_iso = datetime.now(timezone.utc).isoformat()
        if self.use_supabase and self._client is not None:
            rows = (
                self._client.table("items")
                .update({"deleted_at": now_iso})
                .eq("id", item_id)
                .eq("household_id", self._hid(household_id))
                .execute()
                .data
            )
            return bool(rows)

        items = self._read_json(LOCAL_DB_FILE, SEED_ITEMS)
        for it in items:
            if it["id"] == item_id:
                it["deleted_at"] = now_iso
                self._write_json(LOCAL_DB_FILE, items)
                return True
        return False

    def restore_item(self, item_id: str, household_id: str = "") -> bool:
        if self.use_supabase and self._client is not None:
            rows = (
                self._client.table("items")
                .update({"deleted_at": None})
                .eq("id", item_id)
                .eq("household_id", self._hid(household_id))
                .execute()
                .data
            )
            return bool(rows)

        items = self._read_json(LOCAL_DB_FILE, SEED_ITEMS)
        for it in items:
            if it["id"] == item_id:
                it["deleted_at"] = None
                self._write_json(LOCAL_DB_FILE, items)
                return True
        return False

    def touch_item_used(self, item_id: str, household_id: str = "") -> dict[str, Any] | None:
        now_iso = datetime.now(timezone.utc).isoformat()
        if self.use_supabase and self._client is not None:
            rows = (
                self._client.table("items")
                .update({"last_used_at": now_iso})
                .eq("id", item_id)
                .eq("household_id", self._hid(household_id))
                .execute()
                .data
            )
            if not rows:
                return None
            return {"id": item_id, "last_used_at": now_iso, "days_unused": 0}

        items = self._read_json(LOCAL_DB_FILE, SEED_ITEMS)
        for it in items:
            if it["id"] == item_id:
                it["last_used_at"] = now_iso
                self._write_json(LOCAL_DB_FILE, items)
                return {"id": item_id, "last_used_at": now_iso, "days_unused": 0}
        return None

    def get_lifecycle_alerts(
        self, household_id: str = "", expiry_days: int = 30, unused_days: int = 180
    ) -> dict[str, Any]:
        raw = self._list_raw_items(household_id=household_id)
        expired: list[dict[str, Any]] = []
        expiring_soon: list[dict[str, Any]] = []
        dead_stock: list[dict[str, Any]] = []

        for it in raw:
            d_exp = it.get("days_until_expiry")
            if d_exp is not None:
                if d_exp < 0:
                    expired.append(it)
                elif d_exp <= expiry_days:
                    expiring_soon.append(it)
            if it.get("days_unused", 0) >= unused_days:
                dead_stock.append(it)

        expired.sort(key=lambda x: x.get("days_until_expiry", 0))
        expiring_soon.sort(key=lambda x: x.get("days_until_expiry", 999))
        dead_stock.sort(key=lambda x: -x.get("days_unused", 0))

        return {
            "expired": expired,
            "expiring_soon": expiring_soon,
            "dead_stock": dead_stock,
            "counts": {
                "expired": len(expired),
                "expiring_soon": len(expiring_soon),
                "dead_stock": len(dead_stock),
                "total": len(expired) + len(expiring_soon) + len(dead_stock),
            },
        }

    # ---------- DB-Backed AI Daily Quotas (Phase 4B) ----------
    def get_ai_quota_status(self, household_id: str = "") -> dict[str, Any]:
        hid = self._hid(household_id)
        today_str = self._today_bkk().isoformat()
        v_limit = settings.ai_daily_quota_per_household
        m_limit = settings.ai_makeover_daily_limit

        if self.use_supabase and self._client is not None:
            rows = (
                self._client.table("ai_usage_daily")
                .select("vision_calls,makeover_calls")
                .eq("household_id", hid)
                .eq("usage_date", today_str)
                .limit(1)
                .execute()
                .data
            )
            v_used = rows[0]["vision_calls"] if rows else 0
            m_used = rows[0]["makeover_calls"] if rows else 0
        else:
            all_q = self._read_json(LOCAL_QUOTA_FILE, {})
            entry = all_q.get(f"{hid}:{today_str}", {})
            v_used = entry.get("vision_calls", 0)
            m_used = entry.get("makeover_calls", 0)

        return {
            "usage_date": today_str,
            "vision_used": v_used,
            "vision_limit": v_limit,
            "vision_remaining": max(0, v_limit - v_used),
            "makeover_used": m_used,
            "makeover_limit": m_limit,
            "makeover_remaining": max(0, m_limit - m_used),
        }

    def consume_ai_quota(self, kind: str = "vision", household_id: str = "") -> dict[str, Any]:
        hid = self._hid(household_id)
        today_str = self._today_bkk().isoformat()
        status = self.get_ai_quota_status(hid)

        if kind == "makeover":
            if status["makeover_used"] >= status["makeover_limit"]:
                raise ValueError(
                    f"โควตาสร้างภาพหลังจัดเก็บของบ้านวันนี้ครบ {status['makeover_limit']}/{status['makeover_limit']} ภาพแล้วครับ (รีเซ็ตเที่ยงคืน)"
                )
            new_v = status["vision_used"]
            new_m = status["makeover_used"] + 1
        else:
            if status["vision_used"] >= status["vision_limit"]:
                raise ValueError(
                    f"โควตาวิเคราะห์ AI ของบ้านวันนี้ครบ {status['vision_limit']}/{status['vision_limit']} ครั้งแล้วครับ (รีเซ็ตเที่ยงคืน)"
                )
            new_v = status["vision_used"] + 1
            new_m = status["makeover_used"]

        if self.use_supabase and self._client is not None:
            self._client.table("ai_usage_daily").upsert(
                {
                    "household_id": hid,
                    "usage_date": today_str,
                    "vision_calls": new_v,
                    "makeover_calls": new_m,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                },
                on_conflict="household_id,usage_date",
            ).execute()
        else:
            all_q = self._read_json(LOCAL_QUOTA_FILE, {})
            all_q[f"{hid}:{today_str}"] = {
                "vision_calls": new_v,
                "makeover_calls": new_m,
            }
            self._write_json(LOCAL_QUOTA_FILE, all_q)

        return self.get_ai_quota_status(hid)

    # ---------- Room Analyses History Persistence ----------
    def save_room_analysis(self, payload: dict[str, Any], household_id: str = "") -> str:
        meta = {
            "before_path": payload.get("before_path", ""),
            "before_paths": payload.get("before_paths", []),
            "angle_labels": payload.get("angle_labels", []),
            "makeovers": [],
            "after_path": "",
            "budget_thb": payload.get("budget_thb", 2000),
            "room_style": payload.get("room_style", "มินิมอล สบายตา"),
            "room_purpose": payload.get("room_purpose", "ห้องเก็บของ / อเนกประสงค์"),
            "permanent_items": payload.get("permanent_items", ""),
            "analysis_mode": payload.get("analysis_mode", "standard"),
            "estimated_total_thb": payload.get("estimated_total_thb", 0),
            "phase2_total_thb": payload.get("phase2_total_thb", 0),
            "budget_sufficiency_note": payload.get("budget_sufficiency_note", ""),
            "model_used": payload.get("model_used", ""),
            "after_model": "",
        }
        action_plan = {
            "steps": payload.get("steps", []),
            "recommended_gear": payload.get("recommended_gear", []),
            "phase2_gear": payload.get("phase2_gear", []),
            "inventory_zones": payload.get("inventory_zones", []),
        }
        if self.use_supabase and self._client is not None:
            row = (
                self._client.table("room_analyses")
                .insert({
                    "household_id": self._hid(household_id),
                    "image_paths": meta,
                    "clutter_score": payload.get("clutter_score", 70),
                    "clutter_status": payload.get("room_style", "มินิมอล สบายตา"),
                    "summary": payload.get("summary", ""),
                    "hotspots": [],
                    "action_plan": action_plan,
                    "extracted_items": payload.get("extracted_items", []),
                })
                .execute()
                .data[0]
            )
            return row["id"]

        analyses = self._read_json(LOCAL_ANALYSES_FILE, [])
        aid = uuid.uuid4().hex[:12]
        analyses.insert(0, {
            "id": aid,
            "image_paths": meta,
            "clutter_score": payload.get("clutter_score", 70),
            "summary": payload.get("summary", ""),
            "hotspots": [],
            "action_plan": action_plan,
            "extracted_items": payload.get("extracted_items", []),
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        self._write_json(LOCAL_ANALYSES_FILE, analyses[:20])
        return aid

    def read_image_bytes(self, storage_path: str) -> bytes | None:
        """Reads stored JPEG bytes from Supabase Private Bucket or local uploads dir."""
        clean_path = (storage_path or "").strip()
        if not clean_path:
            return None
        if self.use_supabase and self._client is not None:
            try:
                data = self._client.storage.from_(settings.supabase_storage_bucket).download(clean_path)
                return bytes(data) if data else None
            except Exception:
                return None
        local_file = UPLOADS_DIR / clean_path.lstrip("/")
        if local_file.exists():
            return local_file.read_bytes()
        return None

    def get_master_after_image_bytes(
        self,
        analysis_id: str,
        exclude_angle_index: int | None = None,
        household_id: str = "",
    ) -> tuple[bytes | None, str]:
        """Fetches an already-generated After image for cross-angle visual consistency."""
        if not analysis_id:
            return None, ""
        meta: dict[str, Any] = {}
        if self.use_supabase and self._client is not None:
            try:
                rows = (
                    self._client.table("room_analyses")
                    .select("image_paths")
                    .eq("id", analysis_id)
                    .eq("household_id", self._hid(household_id))
                    .limit(1)
                    .execute()
                    .data
                    or []
                )
                if rows and isinstance(rows[0].get("image_paths"), dict):
                    meta = rows[0]["image_paths"]
            except Exception:
                return None, ""
        else:
            for a in self._read_json(LOCAL_ANALYSES_FILE, []):
                if a.get("id") == analysis_id and isinstance(a.get("image_paths"), dict):
                    meta = a["image_paths"]
                    break

        makeovers = [m for m in (meta.get("makeovers") or []) if isinstance(m, dict) and m.get("after_path")]
        candidates = [m for m in makeovers if exclude_angle_index is None or m.get("angle_index") != exclude_angle_index]
        if candidates:
            # Prefer 3D Isometric overview (-1) as Master Reference if present, else first saved angle
            candidates.sort(key=lambda m: m.get("angle_index", 0))
            chosen = candidates[0]
            raw = self.read_image_bytes(chosen.get("after_path", ""))
            if raw:
                return raw, str(chosen.get("angle_label") or f"มุมที่ {chosen.get('angle_index', 0) + 1}")
        return None, ""

    def _merge_makeover_into_meta(
        self,
        meta: dict[str, Any],
        after_path: str,
        after_model: str,
        pins: list[dict[str, Any]],
        before_path: str,
        target_index: int,
        angle_label: str,
    ) -> dict[str, Any]:
        before_paths = meta.get("before_paths") if isinstance(meta.get("before_paths"), list) else []
        angle_labels = meta.get("angle_labels") if isinstance(meta.get("angle_labels"), list) else []
        resolved_before = before_path or (
            before_paths[target_index] if 0 <= target_index < len(before_paths) else meta.get("before_path", "")
        )
        resolved_label = angle_label or (
            angle_labels[target_index] if 0 <= target_index < len(angle_labels) else f"มุมที่ {target_index + 1}"
        )
        makeovers = [m for m in (meta.get("makeovers") or []) if isinstance(m, dict)]
        entry = {
            "angle_index": target_index,
            "angle_label": resolved_label,
            "before_path": resolved_before,
            "after_path": after_path,
            "after_model": after_model,
            "pins": pins,
        }
        updated = False
        for idx, m in enumerate(makeovers):
            if m.get("angle_index") == target_index:
                makeovers[idx] = entry
                updated = True
                break
        if not updated:
            makeovers.append(entry)
        makeovers.sort(key=lambda m: m.get("angle_index", 0))
        meta["makeovers"] = makeovers
        if resolved_before:
            meta["before_path"] = resolved_before
        meta["after_path"] = after_path
        meta["after_model"] = after_model
        return meta

    def attach_makeover_to_analysis(
        self,
        analysis_id: str,
        after_path: str,
        after_model: str,
        pins: list[dict[str, Any]],
        before_path: str = "",
        target_index: int = 0,
        angle_label: str = "",
        household_id: str = "",
    ) -> None:
        if not analysis_id:
            return
        if self.use_supabase and self._client is not None:
            rows = (
                self._client.table("room_analyses")
                .select("image_paths")
                .eq("id", analysis_id)
                .eq("household_id", self._hid(household_id))
                .limit(1)
                .execute()
                .data
            )
            if not rows:
                return
            meta = rows[0].get("image_paths") or {}
            if not isinstance(meta, dict):
                meta = {}
            meta = self._merge_makeover_into_meta(
                meta, after_path, after_model, pins, before_path, target_index, angle_label
            )
            self._client.table("room_analyses").update({
                "image_paths": meta,
                "hotspots": pins,
            }).eq("id", analysis_id).eq("household_id", self._hid(household_id)).execute()
            return

        analyses = self._read_json(LOCAL_ANALYSES_FILE, [])
        for a in analyses:
            if a["id"] == analysis_id:
                meta = a.get("image_paths") or {}
                if not isinstance(meta, dict):
                    meta = {}
                meta = self._merge_makeover_into_meta(
                    meta, after_path, after_model, pins, before_path, target_index, angle_label
                )
                a["image_paths"] = meta
                a["hotspots"] = pins
                self._write_json(LOCAL_ANALYSES_FILE, analyses)
                return

    def list_room_analyses(self, limit: int | None = None, household_id: str = "") -> list[dict[str, Any]]:
        if self.use_supabase and self._client is not None:
            q = (
                self._client.table("room_analyses")
                .select("id,image_paths,clutter_score,summary,hotspots,action_plan,extracted_items,created_at")
                .eq("household_id", self._hid(household_id))
                .order("created_at", desc=True)
            )
            q = q.limit(limit * 3 if (limit and limit > 0) else 1000)
            rows = q.execute().data or []
        else:
            rows = self._read_json(LOCAL_ANALYSES_FILE, [])

        # Option 2: show only analyses that already have an After makeover image
        rows = [
            r for r in rows
            if isinstance(r.get("image_paths"), dict)
            and (r["image_paths"].get("after_path") or r["image_paths"].get("makeovers"))
        ]
        if limit and limit > 0:
            rows = rows[:limit]

        all_paths: list[str] = []
        for r in rows:
            meta = r.get("image_paths") if isinstance(r.get("image_paths"), dict) else {}
            if meta.get("before_path"):
                all_paths.append(meta["before_path"])
            if meta.get("after_path"):
                all_paths.append(meta["after_path"])
            for bp in (meta.get("before_paths") or []):
                if bp:
                    all_paths.append(bp)
            for mk in (meta.get("makeovers") or []):
                if isinstance(mk, dict):
                    if mk.get("before_path"):
                        all_paths.append(mk["before_path"])
                    if mk.get("after_path"):
                        all_paths.append(mk["after_path"])
        signed_map = self._sign_urls_batch(all_paths)

        results = []
        for r in rows:
            meta = r.get("image_paths") if isinstance(r.get("image_paths"), dict) else {}
            plan = r.get("action_plan") if isinstance(r.get("action_plan"), dict) else {}
            steps = plan.get("steps", []) if isinstance(plan, dict) else (r.get("action_plan") or [])
            gear = plan.get("recommended_gear", []) if isinstance(plan, dict) else []
            raw_makeovers = [m for m in (meta.get("makeovers") or []) if isinstance(m, dict)]
            signed_makeovers = []
            for m in raw_makeovers:
                m_idx = m.get("angle_index", 0)
                default_lbl = "🏠 ภาพรวมทั้งห้อง (3D Isometric)" if m_idx == -1 else f"มุมที่ {m_idx + 1}"
                signed_makeovers.append({
                    "angle_index": m_idx,
                    "angle_label": m.get("angle_label") or default_lbl,
                    "before_image_url": signed_map.get(m.get("before_path", ""), ""),
                    "after_image_url": signed_map.get(m.get("after_path", ""), ""),
                    "after_model": m.get("after_model", ""),
                    "pins": m.get("pins") or [],
                })
            if not signed_makeovers and meta.get("after_path"):
                signed_makeovers.append({
                    "angle_index": 0,
                    "angle_label": "มุมที่บันทึกไว้",
                    "before_image_url": signed_map.get(meta.get("before_path", ""), ""),
                    "after_image_url": signed_map.get(meta.get("after_path", ""), ""),
                    "after_model": meta.get("after_model", ""),
                    "pins": r.get("hotspots") or [],
                })
            results.append({
                "id": r["id"],
                "created_at": r.get("created_at", ""),
                "clutter_score": r.get("clutter_score", 70),
                "summary": r.get("summary", ""),
                "budget_thb": meta.get("budget_thb", 2000),
                "room_style": meta.get("room_style", "มินิมอล สบายตา"),
                "room_purpose": meta.get("room_purpose", "ห้องเก็บของ / อเนกประสงค์"),
                "permanent_items": meta.get("permanent_items", ""),
                "analysis_mode": meta.get("analysis_mode", "standard"),
                "estimated_total_thb": meta.get("estimated_total_thb", 0),
                "phase2_total_thb": meta.get("phase2_total_thb", 0),
                "budget_sufficiency_note": meta.get("budget_sufficiency_note", ""),
                "model_used": meta.get("model_used", ""),
                "after_model": meta.get("after_model", ""),
                "before_image_url": signed_map.get(meta.get("before_path", ""), ""),
                "after_image_url": signed_map.get(meta.get("after_path", ""), ""),
                "steps": steps,
                "recommended_gear": gear,
                "phase2_gear": plan.get("phase2_gear", []) if isinstance(plan, dict) else [],
                "inventory_zones": plan.get("inventory_zones", []) if isinstance(plan, dict) else [],
                "makeovers": signed_makeovers,
                "pins": r.get("hotspots") or [],
                "extracted_items": r.get("extracted_items") or [],
            })
        return results


    def count_room_analyses(self, limit: int | None = None, household_id: str = "") -> int:
        if self.use_supabase and self._client is not None:
            q = (
                self._client.table("room_analyses")
                .select("id,image_paths")
                .eq("household_id", self._hid(household_id))
                .order("created_at", desc=True)
            )
            q = q.limit(limit * 3 if (limit and limit > 0) else 1000)
            rows = q.execute().data or []
        else:
            rows = self._read_json(LOCAL_ANALYSES_FILE, [])
        filtered = [
            r for r in rows
            if isinstance(r.get("image_paths"), dict)
            and (r["image_paths"].get("after_path") or r["image_paths"].get("makeovers"))
        ]
        if limit and limit > 0:
            filtered = filtered[:limit]
        return len(filtered)

    def delete_room_analysis(self, analysis_id: str, household_id: str = "") -> bool:
        if not analysis_id:
            return False
        if self.use_supabase and self._client is not None:
            hid = self._hid(household_id)
            rows = (
                self._client.table("room_analyses")
                .select("id,image_paths")
                .eq("id", analysis_id)
                .eq("household_id", hid)
                .limit(1)
                .execute()
                .data
                or []
            )
            if not rows:
                return False
            meta = rows[0].get("image_paths") if isinstance(rows[0].get("image_paths"), dict) else {}
            paths_to_remove: list[str] = []
            for k in ("before_path", "after_path"):
                if meta.get(k):
                    paths_to_remove.append(meta[k])
            for bp in (meta.get("before_paths") or []):
                if bp:
                    paths_to_remove.append(bp)
            for mk in (meta.get("makeovers") or []):
                if isinstance(mk, dict):
                    if mk.get("before_path"):
                        paths_to_remove.append(mk["before_path"])
                    if mk.get("after_path"):
                        paths_to_remove.append(mk["after_path"])
            self._client.table("room_analyses").delete().eq("id", analysis_id).eq("household_id", hid).execute()
            if paths_to_remove:
                try:
                    self._client.storage.from_(settings.supabase_storage_bucket).remove(list(set(paths_to_remove)))
                except Exception:
                    pass
            return True

        rows = self._read_json(LOCAL_ANALYSES_FILE, [])
        new_rows = [r for r in rows if r.get("id") != analysis_id]
        if len(new_rows) == len(rows):
            return False
        self._write_json(LOCAL_ANALYSES_FILE, new_rows)
        return True

store = InventoryStore()
