---
name: ai-smarthome-dev
description: Architecture, security standards, AI design rules, and deployment workflow for the AI SmartHome ("บ้านของฉัน") FastAPI + Supabase + Gemini web/PWA app. Use whenever the user asks to modify code, fix bugs, design features, write patches, review security, run local checks, or deploy updates for AI SmartHome or C:\Project\AI_SmartHome.
---

# ai-smarthome-dev

Comprehensive engineering guide and helper workflow for developing, patching, securing, and deploying the AI SmartHome ("บ้านของฉัน") home-organization web application.

## When to Use

- Developing new features, UI updates, or bug fixes for AI SmartHome (`C:\Project\AI_SmartHome`).
- Modifying Gemini Vision or image-generation prompts in `app/services/ai_proxy.py`.
- Updating FastAPI endpoints, rate limits, or quota logic in `app/main.py` and `app/services/storage_db.py`.
- Reviewing Supabase schema, Row Level Security (RLS), Private Storage, or upload security.
- Packaging ZIP patches or deploying updates to GitHub (`araksasiri/ai-smarthome`) and Render Singapore (`https://ai-smarthome.onrender.com`).

## Architecture & Current Baseline

- **Product Positioning (80/20):** Focus on deep-storage items (boxes, seasonal gear, warranties, tools), fast 3-second search, and budget-aware room organizing. Avoid forcing users to log daily consumables (prevents data decay).
- **Stack:** Python 3.11+, FastAPI, Uvicorn, Jinja2 (Calm Search-First PWA UI), Supabase (PostgreSQL with `pg_trgm` + Auth + Private Storage bucket `home-assets`), Pillow, `qrcode[pil]`, `slowapi`, and `google-genai`.
- **Gemini Model Stack (Model-Agnostic via `.env`):**
  - `AI_VISION_MODEL=gemini-3.5-flash-lite` (standard scan, Pass 1/2 analysis, semantic search, placement advisor, pin locator).
  - `AI_DEEP_VISION_MODEL=gemini-3.8-flash` (deep room analysis mode).
  - `AI_IMAGE_MODEL=gemini-nano-banana-2.1` (on-demand Before/After makeover visualization).
- **Hosting & Local Workspace:**
  - Local Windows PC: `C:\Project\AI_SmartHome`
  - Private GitHub Repo: `araksasiri/ai-smarthome` (branch `main`)
  - Cloud Production: Render Singapore (`https://ai-smarthome.onrender.com`, Free plan spins down after 15 min idle).

## Core AI & Product Rules

1. **Two-Path Makeover Flow (Strict Accuracy Gate):**
   - **Path A (1 photo, or 2-4 photos without a 2D floorplan):** Run single-angle in-place edit (`view_mode="angle"`). Send ONLY the single target Before photo to `AI_IMAGE_MODEL` so camera geometry and aspect ratio stay 100% locked.
   - **Path B (2-4 photos + 2D floorplan):** Lock cleanly to 3D Isometric Whole-Room Overview (`view_mode="isometric_3d"`, `angle_index=-1`) as the single source of truth. Do not offer individual angle generation in this mode to prevent cross-angle drift and save quota.
2. **2D Blueprint & Must-Keep Lock:**
   - Stamp `BACK WALL`, `LEFT WALL`, `RIGHT WALL`, and `FRONT (CUTAWAY OPEN)` onto exported 2D floorplan PNGs and pass extracted layout text.
   - Preserve exact furniture counts from the 2D floorplan and retain large real possessions (suitcases, printers, fans, appliances) neatly organized instead of erasing them.
   - Pin locator (`locate_gear_on_after_image`) must only pin items actually visible in the generated image while keeping original indices.
3. **Organizing Playbook & Store Links:**
   - Support 0-baht DIY mode (`budget_thb=0`), 3-piles + 80/10/10 sorting, flat-surface 10-15% tray rule, and 4 organizing personality profiles.
   - Never let LLMs fabricate direct product URLs (prevents 404s). Generate clean Thai/English search queries and build store search links (IKEA, HomePro, Shopee, Lazada) on the backend.
   - Strip leading step numbers (`1. `, `ขั้นตอนที่ 1:`) in frontend rendering to prevent double numbering.
4. **Dynamic Quotas & Rate Limits:**
   - Never hardcode daily limits in `@limiter.limit(...)` decorators or UI labels. Always derive limits from `settings.ai_makeover_daily_limit` and `settings.ai_daily_quota_per_household` so Render Environment Variables and local `.env` stay in sync.

## Security & Database Standards

- **Multi-Tenant Isolation (RLS):** Keep `ENABLE ROW LEVEL SECURITY` active on every Supabase table (`households`, `household_members`, `rooms`, `zones`, `containers`, `items`, `ai_upload_queue`, `room_analyses`) using `public.is_household_member(household_id)`.
- **Secrets Hygiene:** Keep `SUPABASE_SERVICE_ROLE_KEY`, `GEMINI_API_KEY`, and `APP_SECRET_KEY` strictly on the backend. Never commit `.env` to Git; verify `.gitignore` blocks `.env`, `.venv/`, `data/`, and `logs/`.
- **Image Privacy & Storage:** Never store Base64 in PostgreSQL. Validate uploads by Magic Bytes via Pillow, block `image/svg+xml` (prevents Stored XSS), strip EXIF/GPS metadata, compress to 512-768px (items) or 1024-1600px (rooms), and serve from Private Bucket `home-assets` via short-lived Signed URLs only.
- **Anti-IDOR & Soft Delete:** Use UUID v4 `qr_token` for container peeking with household membership verification. Use `deleted_at` soft delete for items to support Undo Snackbar.

## Development, Patch & Deploy Workflow

1. **Before running locally or deploying:** Run `python scripts/check_env.py` to validate `.env` keys, `.gitignore` safety, and Python syntax across `app/`.
2. **Applying a ZIP patch from Downloads:** Run `powershell -ExecutionPolicy Bypass -File scripts\apply_patch.ps1` (backs up replaced files to `.patch_backups/`, extracts the newest `AI_SmartHome_v*.zip`, runs `py_compile`, and prompts to commit and push).
3. **Deploying local edits to Render:** Run `powershell -ExecutionPolicy Bypass -File scripts\deploy.ps1 -Message "Your commit message"` to run syntax/security checks, confirm `.env` is not staged, commit, and push to `origin main`.
4. **Full Security Gate (before major releases):**
   ```powershell
   ruff check .
   mypy app
   bandit -r app
   pip-audit
   pytest
   ```

## Gotchas

- **Render vs Local `.env`:** Changing an environment variable on Render does not update `C:\Project\AI_SmartHome\.env` on Windows. Update both when testing locally with the same quota.
- **SlowAPI Error Shape:** Default `slowapi` 429 responses use key `error` instead of FastAPI's `detail`. Keep the custom `_custom_rate_limit_handler` in `app/main.py` returning both `detail` and `error`, and parse `err.detail || err.error` in `index.html`.
- **Windows Git CRLF Warnings:** `LF will be replaced by CRLF` warnings on Windows are harmless and can be ignored during `git add .`.
- **Privacy in Public Guides:** Never include personal email addresses or live household Invite Codes in `guide.html`, docs, or shared artifacts.
