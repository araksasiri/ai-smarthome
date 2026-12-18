from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from pathlib import Path
import secrets
import uuid
from typing import Any

from app.core.config import settings
from app.services.storage_db import DATA_DIR, store

LOCAL_AUTH_FILE = DATA_DIR / "local_auth.json"
INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_invite_code(length: int = 6) -> str:
    return "".join(secrets.choice(INVITE_ALPHABET) for _ in range(length))

def _hash_history_pin(pin: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, 120_000)
    return f"{salt.hex()}:{digest.hex()}"


def _verify_history_pin_hash(pin: str, stored: str) -> bool:
    try:
        salt_hex, digest_hex = stored.split(":", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, 120_000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


@dataclass
class AuthContext:
    user_id: str
    email: str
    household_id: str
    household_name: str
    role: str
    invite_code: str


class AuthService:
    def __init__(self) -> None:
        self._anon_client = None

    @property
    def use_supabase(self) -> bool:
        return bool(store.use_supabase and store._client is not None)

    def _get_anon_client(self):
        # Always use a dedicated anon client for user sign-up/sign-in so we never
        # mutate store._client (service_role) auth headers.
        from supabase import create_client

        key = settings.supabase_anon_key or settings.supabase_service_role_key
        return create_client(settings.supabase_url, key)

    # ---------- Local Dev Fallback (when Supabase is not configured) ----------
    def _read_local_auth(self) -> dict[str, Any]:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if not LOCAL_AUTH_FILE.exists():
            default_hid = settings.default_household_id or "local-default-house"
            data = {
                "users": [],
                "households": [
                    {
                        "id": default_hid,
                        "name": "บ้านของฉัน",
                        "invite_code": generate_invite_code(),
                        "created_by": None,
                        "created_at": datetime.now(timezone.utc).isoformat(),
                    }
                ],
                "members": [],
            }
            LOCAL_AUTH_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            return data
        return json.loads(LOCAL_AUTH_FILE.read_text(encoding="utf-8"))

    def _write_local_auth(self, data: dict[str, Any]) -> None:
        LOCAL_AUTH_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def _hash_password(self, password: str, salt: str) -> str:
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
        return dk.hex()

    def _sign_local_token(self, user_id: str, email: str, kind: str = "access", hours: int = 24) -> str:
        exp = int((datetime.now(timezone.utc) + timedelta(hours=hours)).timestamp())
        payload = f"{user_id}|{email}|{kind}|{exp}"
        sig = hmac.new(settings.app_secret_key.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
        return f"local.{payload}.{sig}"

    def _verify_local_token(self, token: str, expected_kind: str = "access") -> tuple[str, str]:
        if not token.startswith("local."):
            raise ValueError("Token ไม่ถูกต้อง")
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Token ไม่ถูกต้อง")
        _, payload, sig = parts
        expected_sig = hmac.new(
            settings.app_secret_key.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            raise ValueError("Token ลายเซ็นไม่ถูกต้อง")
        p_parts = payload.split("|")
        if len(p_parts) != 4:
            raise ValueError("Token รูปแบบไม่ถูกต้อง")
        user_id, email, kind, exp_str = p_parts
        if kind != expected_kind:
            raise ValueError("ประเภท Token ไม่ถูกต้อง")
        if int(exp_str) < int(datetime.now(timezone.utc).timestamp()):
            raise ValueError("เซสชันหมดอายุ กรุณาเข้าสู่ระบบใหม่")
        return user_id, email

    # ---------- Household Resolution & Legacy Claim ----------
    def _ensure_user_household_supabase(
        self,
        user_id: str,
        email: str,
        invite_code: str = "",
        household_name: str = "",
    ) -> dict[str, Any]:
        c = store._client
        clean_code = invite_code.strip().upper()
        clean_name = household_name.strip() or "บ้านของฉัน"

        if clean_code:
            h_rows = (
                c.table("households")
                .select("id,name,invite_code")
                .eq("invite_code", clean_code)
                .limit(1)
                .execute()
                .data
            )
            if not h_rows:
                raise ValueError(f"ไม่พบรหัสเชิญเข้าบ้าน '{clean_code}' กรุณาตรวจสอบอีกครั้ง")
            house = h_rows[0]
            existing_mem = (
                c.table("household_members")
                .select("role")
                .eq("household_id", house["id"])
                .eq("user_id", user_id)
                .limit(1)
                .execute()
                .data
            )
            role = existing_mem[0]["role"] if existing_mem else "member"
            if not existing_mem:
                c.table("household_members").insert({
                    "household_id": house["id"],
                    "user_id": user_id,
                    "role": "member",
                    "email": email,
                }).execute()
            return {
                "household_id": house["id"],
                "household_name": house["name"],
                "invite_code": house["invite_code"],
                "role": role,
            }

        # Check existing membership
        mem_rows = (
            c.table("household_members")
            .select("household_id,role,households(id,name,invite_code)")
            .eq("user_id", user_id)
            .order("joined_at")
            .limit(1)
            .execute()
            .data
        )
        if mem_rows and mem_rows[0].get("households"):
            h = mem_rows[0]["households"]
            return {
                "household_id": h["id"],
                "household_name": h["name"],
                "invite_code": h["invite_code"],
                "role": mem_rows[0]["role"],
            }

        # First-user legacy data claim: if default_household_id has no members yet, assign it!
        default_hid = settings.default_household_id
        if default_hid:
            default_mems = (
                c.table("household_members")
                .select("user_id")
                .eq("household_id", default_hid)
                .limit(1)
                .execute()
                .data
            )
            if not default_mems:
                existing_house = (
                    c.table("households")
                    .select("id,name,invite_code")
                    .eq("id", default_hid)
                    .limit(1)
                    .execute()
                    .data
                )
                if existing_house:
                    house = existing_house[0]
                else:
                    house = (
                        c.table("households")
                        .insert({
                            "id": default_hid,
                            "name": clean_name,
                            "invite_code": generate_invite_code(),
                            "created_by": user_id,
                        })
                        .execute()
                        .data[0]
                    )
                c.table("household_members").insert({
                    "household_id": house["id"],
                    "user_id": user_id,
                    "role": "owner",
                    "email": email,
                }).execute()
                return {
                    "household_id": house["id"],
                    "household_name": house["name"],
                    "invite_code": house["invite_code"],
                    "role": "owner",
                }

        # Otherwise create a brand new household
        new_house = (
            c.table("households")
            .insert({
                "name": clean_name,
                "invite_code": generate_invite_code(),
                "created_by": user_id,
            })
            .execute()
            .data[0]
        )
        c.table("household_members").insert({
            "household_id": new_house["id"],
            "user_id": user_id,
            "role": "owner",
            "email": email,
        }).execute()
        return {
            "household_id": new_house["id"],
            "household_name": new_house["name"],
            "invite_code": new_house["invite_code"],
            "role": "owner",
        }

    def _ensure_user_household_local(
        self,
        user_id: str,
        email: str,
        invite_code: str = "",
        household_name: str = "",
    ) -> dict[str, Any]:
        data = self._read_local_auth()
        clean_code = invite_code.strip().upper()
        clean_name = household_name.strip() or "บ้านของฉัน"

        if clean_code:
            house = next((h for h in data["households"] if h["invite_code"] == clean_code), None)
            if not house:
                raise ValueError(f"ไม่พบรหัสเชิญเข้าบ้าน '{clean_code}' กรุณาตรวจสอบอีกครั้ง")
            mem = next((m for m in data["members"] if m["household_id"] == house["id"] and m["user_id"] == user_id), None)
            if not mem:
                data["members"].append({
                    "household_id": house["id"],
                    "user_id": user_id,
                    "role": "member",
                    "email": email,
                    "joined_at": datetime.now(timezone.utc).isoformat(),
                })
                self._write_local_auth(data)
            return {
                "household_id": house["id"],
                "household_name": house["name"],
                "invite_code": house["invite_code"],
                "role": mem["role"] if mem else "member",
            }

        mem = next((m for m in data["members"] if m["user_id"] == user_id), None)
        if mem:
            house = next((h for h in data["households"] if h["id"] == mem["household_id"]), None)
            if house:
                return {
                    "household_id": house["id"],
                    "household_name": house["name"],
                    "invite_code": house["invite_code"],
                    "role": mem["role"],
                }

        default_hid = settings.default_household_id or "local-default-house"
        has_default_owner = any(m["household_id"] == default_hid for m in data["members"])
        if not has_default_owner and data["households"]:
            house = next((h for h in data["households"] if h["id"] == default_hid), data["households"][0])
        else:
            house = {
                "id": uuid.uuid4().hex[:12],
                "name": clean_name,
                "invite_code": generate_invite_code(),
                "created_by": user_id,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            data["households"].append(house)

        data["members"].append({
            "household_id": house["id"],
            "user_id": user_id,
            "role": "owner",
            "email": email,
            "joined_at": datetime.now(timezone.utc).isoformat(),
        })
        self._write_local_auth(data)
        return {
            "household_id": house["id"],
            "household_name": house["name"],
            "invite_code": house["invite_code"],
            "role": "owner",
        }

    # ---------- Public Auth Actions ----------
    def register(
        self,
        email: str,
        password: str,
        invite_code: str = "",
        household_name: str = "",
    ) -> dict[str, Any]:
        clean_email = email.strip().lower()
        if not clean_email or "@" not in clean_email:
            raise ValueError("กรุณากรอกอีเมลให้ถูกต้อง")
        if len(password) < 6:
            raise ValueError("รหัสผ่านต้องมีอย่างน้อย 6 ตัวอักษร")

        if self.use_supabase:
            # Validate invite code before creating user if provided
            clean_code = invite_code.strip().upper()
            if clean_code:
                found = (
                    store._client.table("households")
                    .select("id")
                    .eq("invite_code", clean_code)
                    .limit(1)
                    .execute()
                    .data
                )
                if not found:
                    raise ValueError(f"ไม่พบรหัสเชิญเข้าบ้าน '{clean_code}' กรุณาตรวจสอบอีกครั้ง")

            client = self._get_anon_client()
            try:
                res = client.auth.sign_up({"email": clean_email, "password": password})
            except Exception as err:
                msg = str(err)
                if "already registered" in msg.lower() or "already exists" in msg.lower():
                    raise ValueError("อีเมลนี้ถูกใช้งานแล้ว กรุณาเข้าสู่ระบบแทน") from err
                raise ValueError(f"สมัครสมาชิกไม่สำเร็จ: {msg}") from err

            user = getattr(res, "user", None)
            session = getattr(res, "session", None)
            if not user:
                raise ValueError("ไม่สามารถสร้างบัญชีผู้ใช้ได้ กรุณาลองใหม่")

            house_info = self._ensure_user_household_supabase(
                user.id, clean_email, invite_code=clean_code, household_name=household_name
            )
            if not session:
                return {
                    "needs_email_confirmation": True,
                    "message": "สมัครสมาชิกสำเร็จ! กรุณายืนยันอีเมลในกล่องจดหมาย แล้วกลับมาเข้าสู่ระบบครับ",
                    "user": {"id": user.id, "email": clean_email},
                    "household": house_info,
                }
            return {
                "needs_email_confirmation": False,
                "access_token": session.access_token,
                "refresh_token": session.refresh_token,
                "user": {"id": user.id, "email": clean_email},
                "household": house_info,
            }

        # Local fallback
        data = self._read_local_auth()
        if any(u["email"] == clean_email for u in data["users"]):
            raise ValueError("อีเมลนี้ถูกใช้งานแล้ว กรุณาเข้าสู่ระบบแทน")
        salt = secrets.token_hex(16)
        uid = uuid.uuid4().hex[:12]
        data["users"].append({
            "id": uid,
            "email": clean_email,
            "salt": salt,
            "password_hash": self._hash_password(password, salt),
        })
        self._write_local_auth(data)
        house_info = self._ensure_user_household_local(
            uid, clean_email, invite_code=invite_code, household_name=household_name
        )
        return {
            "needs_email_confirmation": False,
            "access_token": self._sign_local_token(uid, clean_email, "access", hours=24),
            "refresh_token": self._sign_local_token(uid, clean_email, "refresh", hours=24 * 30),
            "user": {"id": uid, "email": clean_email},
            "household": house_info,
        }

    def login(self, email: str, password: str) -> dict[str, Any]:
        clean_email = email.strip().lower()
        if not clean_email or not password:
            raise ValueError("กรุณากรอกอีเมลและรหัสผ่าน")

        if self.use_supabase:
            client = self._get_anon_client()
            try:
                res = client.auth.sign_in_with_password({"email": clean_email, "password": password})
            except Exception as err:
                msg = str(err).lower()
                if "email not confirmed" in msg:
                    raise ValueError("กรุณายืนยันอีเมลในกล่องจดหมายก่อนเข้าสู่ระบบ") from err
                raise ValueError("อีเมลหรือรหัสผ่านไม่ถูกต้อง") from err

            user = getattr(res, "user", None)
            session = getattr(res, "session", None)
            if not user or not session:
                raise ValueError("อีเมลหรือรหัสผ่านไม่ถูกต้อง")

            house_info = self._ensure_user_household_supabase(user.id, user.email or clean_email)
            return {
                "access_token": session.access_token,
                "refresh_token": session.refresh_token,
                "user": {"id": user.id, "email": user.email or clean_email},
                "household": house_info,
            }

        data = self._read_local_auth()
        user = next((u for u in data["users"] if u["email"] == clean_email), None)
        if not user or self._hash_password(password, user["salt"]) != user["password_hash"]:
            raise ValueError("อีเมลหรือรหัสผ่านไม่ถูกต้อง")
        house_info = self._ensure_user_household_local(user["id"], clean_email)
        return {
            "access_token": self._sign_local_token(user["id"], clean_email, "access", hours=24),
            "refresh_token": self._sign_local_token(user["id"], clean_email, "refresh", hours=24 * 30),
            "user": {"id": user["id"], "email": clean_email},
            "household": house_info,
        }

    def refresh(self, refresh_token: str) -> dict[str, Any]:
        if not refresh_token:
            raise ValueError("ไม่มี refresh token")
        if self.use_supabase:
            client = self._get_anon_client()
            try:
                res = client.auth.refresh_session(refresh_token)
            except Exception as err:
                raise ValueError("เซสชันหมดอายุ กรุณาเข้าสู่ระบบใหม่") from err
            user = getattr(res, "user", None)
            session = getattr(res, "session", None)
            if not user or not session:
                raise ValueError("เซสชันหมดอายุ กรุณาเข้าสู่ระบบใหม่")
            house_info = self._ensure_user_household_supabase(user.id, user.email or "")
            return {
                "access_token": session.access_token,
                "refresh_token": session.refresh_token,
                "user": {"id": user.id, "email": user.email or ""},
                "household": house_info,
            }

        uid, email = self._verify_local_token(refresh_token, expected_kind="refresh")
        house_info = self._ensure_user_household_local(uid, email)
        return {
            "access_token": self._sign_local_token(uid, email, "access", hours=24),
            "refresh_token": self._sign_local_token(uid, email, "refresh", hours=24 * 30),
            "user": {"id": uid, "email": email},
            "household": house_info,
        }

    def verify_token(self, token: str) -> AuthContext:
        if not token:
            raise ValueError("กรุณาเข้าสู่ระบบก่อนใช้งาน")

        if self.use_supabase:
            try:
                res = store._client.auth.get_user(token)
                user = getattr(res, "user", None)
            except Exception as err:
                raise ValueError("เซสชันหมดอายุหรือไม่ถูกต้อง กรุณาเข้าสู่ระบบใหม่") from err
            if not user:
                raise ValueError("เซสชันไม่ถูกต้อง กรุณาเข้าสู่ระบบใหม่")
            email = user.email or ""
            house_info = self._ensure_user_household_supabase(user.id, email)
            return AuthContext(
                user_id=user.id,
                email=email,
                household_id=house_info["household_id"],
                household_name=house_info["household_name"],
                role=house_info["role"],
                invite_code=house_info["invite_code"],
            )

        uid, email = self._verify_local_token(token, expected_kind="access")
        house_info = self._ensure_user_household_local(uid, email)
        return AuthContext(
            user_id=uid,
            email=email,
            household_id=house_info["household_id"],
            household_name=house_info["household_name"],
            role=house_info["role"],
            invite_code=house_info["invite_code"],
        )

    def list_household_members(self, household_id: str) -> list[dict[str, Any]]:
        if self.use_supabase:
            rows = (
                store._client.table("household_members")
                .select("user_id,email,role,joined_at")
                .eq("household_id", household_id)
                .order("joined_at")
                .execute()
                .data
                or []
            )
            return rows
        data = self._read_local_auth()
        return [m for m in data["members"] if m["household_id"] == household_id]

    def join_household(self, ctx: AuthContext, invite_code: str) -> dict[str, Any]:
        clean_code = invite_code.strip().upper()
        if not clean_code:
            raise ValueError("กรุณาระบุรหัสเชิญเข้าบ้าน")
        if self.use_supabase:
            h_rows = (
                store._client.table("households")
                .select("id,name,invite_code")
                .eq("invite_code", clean_code)
                .limit(1)
                .execute()
                .data
            )
            if not h_rows:
                raise ValueError(f"ไม่พบรหัสเชิญเข้าบ้าน '{clean_code}'")
            target = h_rows[0]
            if target["id"] != ctx.household_id:
                # Switch user's active membership to the target household
                store._client.table("household_members").delete().eq("user_id", ctx.user_id).execute()
                store._client.table("household_members").insert({
                    "household_id": target["id"],
                    "user_id": ctx.user_id,
                    "role": "member",
                    "email": ctx.email,
                }).execute()
            return {
                "household_id": target["id"],
                "household_name": target["name"],
                "invite_code": target["invite_code"],
                "role": "member",
            }

        data = self._read_local_auth()
        target = next((h for h in data["households"] if h["invite_code"] == clean_code), None)
        if not target:
            raise ValueError(f"ไม่พบรหัสเชิญเข้าบ้าน '{clean_code}'")
        data["members"] = [m for m in data["members"] if m["user_id"] != ctx.user_id]
        data["members"].append({
            "household_id": target["id"],
            "user_id": ctx.user_id,
            "role": "member",
            "email": ctx.email,
            "joined_at": datetime.now(timezone.utc).isoformat(),
        })
        self._write_local_auth(data)
        return {
            "household_id": target["id"],
            "household_name": target["name"],
            "invite_code": target["invite_code"],
            "role": "member",
        }

    def regenerate_invite_code(self, ctx: AuthContext) -> str:
        if ctx.role != "owner":
            raise ValueError("เฉพาะเจ้าของบ้านเท่านั้นที่เปลี่ยนรหัสเชิญได้")
        new_code = generate_invite_code()
        if self.use_supabase:
            store._client.table("households").update({"invite_code": new_code}).eq("id", ctx.household_id).execute()
            return new_code
        data = self._read_local_auth()
        for h in data["households"]:
            if h["id"] == ctx.household_id:
                h["invite_code"] = new_code
                break
        self._write_local_auth(data)
        return new_code


    def get_history_pin_hash(self, household_id: str) -> str | None:
        if not household_id:
            return None
        if self.use_supabase:
            try:
                rows = (
                    store._client.table("households")
                    .select("history_pin_hash")
                    .eq("id", household_id)
                    .limit(1)
                    .execute()
                    .data
                    or []
                )
                if rows:
                    val = rows[0].get("history_pin_hash")
                    return str(val) if val else None
            except Exception:
                return None
            return None
        data = self._read_local_auth()
        for h in data.get("households", []):
            if h.get("id") == household_id:
                val = h.get("history_pin_hash")
                return str(val) if val else None
        return None

    def set_history_pin(self, ctx: AuthContext, pin: str) -> bool:
        if ctx.role != "owner":
            raise ValueError("เฉพาะเจ้าของบ้านเท่านั้นที่ตั้งหรือปิด PIN ประวัติได้")
        clean = (pin or "").strip()
        if clean:
            if not (clean.isdigit() and 4 <= len(clean) <= 6):
                raise ValueError("กรุณากรอก PIN เป็นตัวเลข 4–6 หลัก")
            new_hash: str | None = _hash_history_pin(clean)
        else:
            new_hash = None

        if self.use_supabase:
            try:
                store._client.table("households").update({"history_pin_hash": new_hash}).eq("id", ctx.household_id).execute()
            except Exception as err:
                raise ValueError(
                    "ยังไม่ได้เพิ่มคอลัมน์ history_pin_hash ใน Supabase กรุณารันไฟล์ supabase_phase4d_history_pin.sql ก่อนครับ"
                ) from err
            return bool(new_hash)

        data = self._read_local_auth()
        for h in data.get("households", []):
            if h.get("id") == ctx.household_id:
                h["history_pin_hash"] = new_hash
                break
        self._write_local_auth(data)
        return bool(new_hash)

    def verify_history_pin(self, household_id: str, pin: str) -> tuple[bool, bool]:
        """Returns (pin_enabled, is_valid)."""
        stored = self.get_history_pin_hash(household_id)
        if not stored:
            return (False, True)
        clean = (pin or "").strip()
        if not clean:
            return (True, False)
        return (True, _verify_history_pin_hash(clean, stored))

    def send_password_reset_email(self, email: str, redirect_to: str) -> None:
        clean_email = (email or "").strip().lower()
        if "@" not in clean_email:
            raise ValueError("กรุณากรอกอีเมลให้ถูกต้อง")
        if self.use_supabase:
            import urllib.parse
            import urllib.request

            base_url = settings.supabase_url.rstrip("/")
            api_key = settings.supabase_anon_key or settings.supabase_service_role_key
            q = urllib.parse.urlencode({"redirect_to": redirect_to})
            url = f"{base_url}/auth/v1/recover?{q}"
            payload = json.dumps({"email": clean_email}).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                method="POST",
                headers={
                    "apikey": api_key,
                    "Content-Type": "application/json",
                },
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp.read()
            return
        raise ValueError("โหมดทดสอบในเครื่อง (Local JSON) ไม่รองรับการส่งอีเมลรีเซ็ตรหัสผ่าน")

    def change_password(self, ctx: AuthContext, new_password: str) -> None:
        if not new_password or len(new_password) < 6:
            raise ValueError("รหัสผ่านใหม่ต้องมีอย่างน้อย 6 ตัวอักษร")
        if self.use_supabase:
            store._client.auth.admin.update_user_by_id(ctx.user_id, {"password": new_password})
            return
        data = self._read_local_auth()
        for u in data.get("users", []):
            if u.get("id") == ctx.user_id:
                salt = secrets.token_hex(8)
                pw_hash = hashlib.sha256(f"{salt}:{new_password}".encode("utf-8")).hexdigest()
                u["password_hash"] = f"{salt}:{pw_hash}"
                break
        self._write_local_auth(data)

auth_service = AuthService()
