#!/usr/bin/env python3
"""Health & security check for AI SmartHome local workspace (C:\Project\AI_SmartHome)."""
from __future__ import annotations

import compileall
import sys
from pathlib import Path

REQUIRED_ENV_KEYS = [
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "GEMINI_API_KEY",
]

RECOMMENDED_ENV_KEYS = [
    "AI_VISION_MODEL",
    "AI_DEEP_VISION_MODEL",
    "AI_IMAGE_MODEL",
    "AI_DAILY_QUOTA_PER_HOUSEHOLD",
    "AI_MAKEOVER_DAILY_LIMIT",
]


def parse_env_file(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    if not path.exists():
        return data
    for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        data[k.strip()] = v.strip().strip('"').strip("'")
    return data


def main() -> int:
    quiet_ok = "--quiet-ok" in sys.argv
    project_root = Path(__file__).resolve().parent.parent
    errors: list[str] = []
    warnings: list[str] = []

    # 1. Check .gitignore protects .env
    gitignore = project_root / ".gitignore"
    if not gitignore.exists():
        errors.append(".gitignore is missing (risk of committing .env secrets)")
    else:
        gi_text = gitignore.read_text(encoding="utf-8", errors="ignore")
        if ".env" not in gi_text:
            errors.append(".gitignore does not list '.env'!")

    # 2. Check .env keys
    env_file = project_root / ".env"
    if not env_file.exists():
        warnings.append(".env file not found (copy .env.example to .env for local runs)")
    else:
        env_map = parse_env_file(env_file)
        for key in REQUIRED_ENV_KEYS:
            if not env_map.get(key):
                errors.append(f"Missing required key in .env: {key}")
        for key in RECOMMENDED_ENV_KEYS:
            if not env_map.get(key):
                warnings.append(f"Optional key not set in .env (using code default): {key}")

    # 3. Check Python syntax under app/
    app_dir = project_root / "app"
    if app_dir.exists():
        ok = compileall.compile_dir(str(app_dir), quiet=1)
        if not ok:
            errors.append("Python syntax error detected inside app/")
    else:
        warnings.append("app/ directory not found in project root")

    if errors:
        print("[FAIL] AI SmartHome environment check found issues:")
        for e in errors:
            print(f"  - ERROR: {e}")
        for w in warnings:
            print(f"  - WARN:  {w}")
        return 1

    if warnings or not quiet_ok:
        print("[OK] AI SmartHome environment & syntax check passed.")
        for w in warnings:
            print(f"  - WARN: {w}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
