import json
from functools import lru_cache
from pathlib import Path
from typing import Any

PLAYBOOK_PATH = Path(__file__).resolve().parent.parent / "core" / "organizing_playbook.json"
DEFAULT_PROFILE_KEY = "visible_detailed"
DEFAULT_ROOM_KEY = "ห้องเก็บของ / อเนกประสงค์"


@lru_cache(maxsize=1)
def get_playbook() -> dict[str, Any]:
    with PLAYBOOK_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_profile(profile_key: str | None) -> tuple[str, dict[str, Any]]:
    pb = get_playbook()
    profiles = pb.get("personality_profiles", {})
    key = (profile_key or "").strip().lower()
    if key in profiles:
        return key, profiles[key]
    return DEFAULT_PROFILE_KEY, profiles.get(DEFAULT_PROFILE_KEY, {})


def resolve_room_rule(room_purpose: str | None) -> tuple[str, dict[str, Any]]:
    pb = get_playbook()
    rules = pb.get("room_rules", {})
    clean = (room_purpose or "").strip().lower()
    if clean:
        for room_key, rule in rules.items():
            if room_key.lower() in clean or clean in room_key.lower():
                return room_key, rule
            for alias in rule.get("aliases", []):
                if alias.lower() in clean:
                    return room_key, rule
    return DEFAULT_ROOM_KEY, rules.get(DEFAULT_ROOM_KEY, {})


def build_pass1_playbook_prompt(room_purpose: str | None) -> str:
    pb = get_playbook()
    uni = pb.get("universal_rules", {})
    room_key, room_rule = resolve_room_rule(room_purpose)
    expected = ", ".join(room_rule.get("expected", []))
    out_of_place = ", ".join(room_rule.get("out_of_place_examples", []))
    return (
        f"\n[หลักการสำรวจจาก Organizing Playbook — หมวดห้อง: {room_key}]\n"
        f"- ของที่ควรอยู่ในห้องนี้: {expected}\n"
        f"- ตัวอย่าง 'ของผิดห้อง' ที่ควรชี้เป้าให้ย้ายออก (out_of_place_items): {out_of_place}\n"
        f"- กฎพื้นที่แนวราบ (flat_surface_issues): {uni.get('flat_surface_rule', '')}\n"
    )


def build_pass2_playbook_prompt(
    budget_thb: int,
    organizing_profile: str | None,
    room_purpose: str | None,
) -> str:
    pb = get_playbook()
    uni = pb.get("universal_rules", {})
    mode_key = "zero_baht" if int(budget_thb) <= 0 else "standard"
    budget_cfg = pb.get("budget_modes", {}).get(mode_key, {})
    prof_key, prof_cfg = resolve_profile(organizing_profile)
    room_key, room_rule = resolve_room_rule(room_purpose)

    three_piles_text = " | ".join(uni.get("three_piles", []))
    diy_examples = " ; ".join(room_rule.get("diy_zero_baht", []))

    return (
        "\n[หลักการจัดบ้านอย่างเป็นระบบ — Organizing Playbook ที่ต้องยึดถือ]\n"
        f"1) กฎคัดออก 3 กอง + สูตร 80/10/10: {three_piles_text}\n"
        f"2) กฎพื้นที่แนวราบ & ถาดจำกัดเขต: {uni.get('flat_surface_rule', '')}\n"
        f"3) กฎปิดฝา vs เปิดฝา: {uni.get('lid_rule', '')}\n"
        f"4) โหมดงบประมาณ ({budget_cfg.get('label', mode_key)}): {budget_cfg.get('prompt_rule', '')}\n"
        f"5) สไตล์คนอยู่ ({prof_cfg.get('label', prof_key)}): {prof_cfg.get('container_rule', '')}\n"
        f"6) เคล็ดลับเฉพาะสำหรับ '{room_key}': {room_rule.get('special_tip', '')}\n"
        f"7) ตัวอย่างไอเดีย DIY 0 บาทสำหรับห้องนี้ (ปรับให้เข้ากับของที่เห็นจริงในภาพ): {diy_examples}\n"
    )


def build_makeover_visual_directive(
    budget_thb: int,
    organizing_profile: str | None,
    room_purpose: str | None,
) -> str:
    pb = get_playbook()
    mode_key = "zero_baht" if int(budget_thb) <= 0 else "standard"
    budget_cfg = pb.get("budget_modes", {}).get(mode_key, {})
    _, prof_cfg = resolve_profile(organizing_profile)
    parts = [
        budget_cfg.get("visual_directive", ""),
        prof_cfg.get("visual_directive", ""),
        "Keep floor and flat tabletops clear (at most one compact 10-15% containment tray on tables if needed).",
    ]
    return " ".join(p.strip() for p in parts if p and p.strip())
