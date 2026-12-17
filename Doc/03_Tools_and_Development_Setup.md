# เครื่องมือที่ต้องใช้และขั้นตอนการพัฒนา (Tools & Development Workflow)

เอกสารนี้สรุปเครื่องมือ, Python Packages และลำดับขั้นตอนการพัฒนาสำหรับโฟลเดอร์ `C:\Project\AI_SmartHome`

## 1. Python Packages ที่ใช้งาน

| หมวดหมู่ | แพ็กเกจ | หน้าที่หลัก |
| :--- | :--- | :--- |
| **Web & Validation** | `fastapi`, `uvicorn[standard]`, `jinja2`, `python-multipart`, `pydantic-settings` | รัน Web/API, รับอัปโหลดรูป, จัดการ `.env` และ Validate Input/Output |
| **Supabase & AI** | `supabase`, `google-genai` | เชื่อมต่อ PostgreSQL/Auth/Storage และเรียก Gemini Flash แบบ Structured JSON |
| **Image & QR** | `pillow`, `qrcode[pil]` | ตรวจ Magic Bytes ของภาพ, ย่อขนาดภาพ 2 ระดับ, ล้าง EXIF/GPS และสร้าง QR Code |
| **Security & Rate Limit** | `slowapi` | จำกัดโควตาการเรียก AI API ต่อบ้าน (ป้องกันค่าใช้จ่ายบานปลาย) |
| **Dev & Security Gate** | `ruff`, `mypy`, `bandit`, `pip-audit`, `pytest`, `pre-commit` | ตรวจมาตรฐานโค้ด, Type Check และสแกนช่องโหว่ความปลอดภัยก่อน Commit |

## 2. เครื่องมือระดับระบบ (CLI Tools)

1. **Python 3.11+** (แนะนำติดตั้ง `uv` เพิ่มเติมหากต้องการจัดการ Environment ที่เร็วกว่า `pip`)
2. **Git + `gitleaks` (ร่วมกับ `pre-commit`):** บล็อกการเผลอ Commit ไฟล์ `.env` หรือ API Key ขึ้น Git
3. **Supabase CLI:** สำหรับเก็บเวอร์ชันไฟล์ SQL Migration และทดสอบ RLS ในเครื่อง

## 3. ขั้นตอนการพัฒนาตามลำดับ (Step-by-Step Development Flow)

### ขั้นเตรียมการ (Project Setup)
1. ตั้งค่า Git Repository (`git init`) และตรวจสอบว่า `.gitignore` บล็อก `.env` เรียบร้อยแล้ว
2. สร้างโปรเจกต์บน Supabase, สร้าง Private Storage Bucket ชื่อ `home-assets` และรันไฟล์ `Doc/04_Supabase_Migration_v1.sql`
3. คัดลอก `.env.example` เป็น `.env` และใส่ค่า `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` และ `GEMINI_API_KEY`

### Phase 1: Core Web App, Relational DB & Bulk AI Upload (สัปดาห์ที่ 1–5)
1. ขึ้นโครงสร้าง FastAPI (`app/main.py`, `app/core/config.py`, `app/core/security.py`, `app/routers/`)
2. สร้างหน้า **Search-First Dashboard** (ต่อยอด CSS/UX จาก Phase 0 Prototype) พร้อม CRUD สิ่งของและ Soft Delete + Undo Snackbar
3. พัฒนา Image Validator (Pillow ตรวจ Magic Bytes + ล้าง EXIF + ย่อขนาด 512–768px) และ Upload เข้า Private Bucket
4. พัฒนา AI Proxy Endpoint (`POST /api/ai/scan-items`) รองรับ Bulk Drag-and-Drop + Review Queue
5. พัฒนาระบบ Dual Labeling (สร้างไฟล์พิมพ์ QR Code ด้วย `qrcode` + รหัสสั้นเขียนมือ `A-01`)
6. ผ่าน Security Gate ก่อนขึ้น Alpha (ทดสอบ RLS ข้ามบ้าน, บล็อก SVG, ตรวจ Private Storage)

### Phase 2: Real 3-Angle Room Analyzer & Mobile Web Capture (สัปดาห์ที่ 6–10)
1. เพิ่มโปรไฟล์บีบอัดภาพห้อง 1024–1280px (รักษา Aspect Ratio) และ Endpoint `POST /api/ai/analyze-room`
2. สร้างหน้า **Review Checklist** ให้ผู้ใช้ติ๊กเลือกสิ่งของที่ AI สกัดได้ก่อนนำเข้าตาราง `items`
3. พัฒนาหน้า **Mobile Web Quick-Capture** (`capture="environment"`) และ Web QR Scanner (`html5-qrcode`)
4. ผ่าน Security Gate ก่อนขึ้น Closed Beta (ทดสอบ Rate Limit, CSP/HSTS Headers, EXIF Strip)

### Phase 3: Lifecycle & Decluttering Engine (สัปดาห์ที่ 11–16)
1. เพิ่มตัวกรอง Smart Dead Stock (เฉพาะกลุ่ม "ใช้นานๆ ครั้ง / ตามฤดูกาล") และหน้า Pre-Shopping Web Check
2. พัฒนา Scheduled Job แจ้งเตือนวันหมดอายุผ่าน **Email Digest / LINE Messaging API**

### Phase 4: Household Multi-User & 2D Floorplan (สัปดาห์ที่ 17–24)
1. เปิดระบบเชิญสมาชิกเข้า `household_members` และ 1-Tap Borrow/Return Log
2. พัฒนา Interactive 2D Floorplan บนจอเว็บผูกกับตาราง `rooms`, `zones`, `containers`

## 4. คำสั่งตรวจสอบความปลอดภัยก่อน Commit (Security Gate Commands)

```powershell
ruff check .
mypy app
bandit -r app
pip-audit
pytest
```
