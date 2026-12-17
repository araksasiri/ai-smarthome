# เอกสารออกแบบระบบและมาตรฐานความปลอดภัย (Python / FastAPI Edition)

เอกสารฉบับนี้กำหนดสถาปัตยกรรมทางเทคนิค โครงสร้างฐานข้อมูล (Supabase PostgreSQL), ข้อกำหนด API และมาตรฐานการเขียนโค้ดอย่างปลอดภัย (Secure Coding) เพื่อใช้เป็นพิมพ์เขียว (Blueprint) ตั้งแต่เริ่มพัฒนา Phase 1 ของแผนงาน **Web-First v3.0** โดยวางโครงสร้างรองรับการขยายสู่ Phase 2–4 ได้โดยไม่ต้องรื้อระบบใหม่

# 1. สถาปัตยกรรมระบบภาพรวม (System Architecture)

| ชั้นระบบ (Layer) | เทคโนโลยีแนะนำ (Recommended Stack) | บทบาทหน้าที่หลัก |
| :--- | :--- | :--- |
| Frontend Web / PWA | FastAPI + Jinja2 + HTMX + Tailwind CSS (หรือแยก Frontend) | Search-First Dashboard, Bulk Drag-and-Drop, Mobile Quick-Capture, Web QR Scan |
| Client-Side Cache & Image | IndexedDB (Dexie.js) + HTML5 Canvas Engine | แคชค้นหาเร็วฝั่งเบราว์เซอร์, ย่อขนาดภาพ 2 ระดับ และล้าง EXIF/GPS ก่อนอัปโหลด |
| Backend / AI Proxy | FastAPI (Python Async) + Pydantic + SlowAPI | ซ่อน API Key, ตรวจสิทธิ์ (AuthZ), Rate Limiting, Validate JSON และเรียก Vision AI |
| Database & Auth | Supabase PostgreSQL + Auth + Realtime + RLS | จัดเก็บ Relational Schema, ค้นหาด้วย `pg_trgm`, แยกข้อมูลรายบ้านด้วย RLS |
| Object Storage | Supabase Storage (Private) / Cloudflare R2 | เก็บไฟล์ภาพบีบอัดจริงแยกตาม `household_id` เข้าถึงผ่าน Signed URL เท่านั้น |
| Vision AI & Alerts | Model-Agnostic Gemini Flash + Email / LINE API | สกัดข้อมูลสิ่งของ, วิเคราะห์ห้อง 3 มุม และแจ้งเตือนวันหมดอายุใน Phase 3 |

## กระแสการทำงานหลักของข้อมูล (Core Data Flow)

1. **Client Pre-processing:** ผู้ใช้ลากรูปเข้าเว็บหรือถ่ายจาก Mobile Web Quick-Capture → HTML5 Canvas ย่อขนาดภาพ (**512–768px** รายชิ้น / **1024–1280px** ห้อง) พร้อมรักษา Aspect Ratio และลบ EXIF/GPS Metadata อัตโนมัติ
2. **Secure Upload:** Client ขอ Signed Upload URL จาก Backend → อัปโหลดไฟล์ตรงเข้า Private Bucket (`home-assets/{household_id}/...`) → บันทึกคิวลง `ai_upload_queue`
3. **AI Processing & Review:** Backend Proxy เรียก Vision AI ด้วย Structured Output Schema → ตรวจสอบ JSON ด้วย Pydantic → ส่งกลับหน้า **Review Queue / Checklist** ให้ผู้ใช้ยืนยันก่อนบันทึกลง `items`

# 2. การออกแบบฐานข้อมูลและ Storage (Database & Storage Design)

## 2.1 โครงสร้างตารางหลัก (Entity Summary)

| ตาราง (Table) | หน้าที่หลักและคอลัมน์สำคัญ | เฟสที่เริ่มใช้ |
| :--- | :--- | :---: |
| `households`, `household_members` | พื้นที่บ้านและสิทธิ์สมาชิก (`owner`, `admin`, `member`) ใช้ควบคุม RLS ทุกตาราง | Phase 1 → 4 |
| `rooms`, `zones`, `containers` | พิกัดเชิงสัมพันธ์ (`Room → Zone → Container`) ผูก `short_code` (`A-01`) และ `qr_token` (UUID) | Phase 1 → 4 |
| `items` | รายการของ, `image_path`, `frequency`, `expiry_date`, `last_verified_at`, `status`, `deleted_at` | Phase 1 → 4 |
| `ai_upload_queue` | คิวรูป Bulk / Mobile Capture (`status`, `ai_extracted_items` JSONB) รอยืนยันนำเข้า | Phase 1 → 2 |
| `room_analyses` | ประวัติวิเคราะห์ห้อง 3 มุม (`image_paths`, `clutter_score`, `hotspots`, `action_plan`) | Phase 2 |

## 2.2 กฎการออกแบบฐานข้อมูลที่สำคัญ (Key Schema Rules)

- **ห้ามเก็บ Base64 ใน PostgreSQL:** คอลัมน์ `image_path` เก็บเฉพาะ Storage Path (เช่น `{household_id}/items/{uuid}.jpg`) เพื่อคุมขนาดฐานข้อมูลและลดความหน่วงในการ Query
- **ค้นหาภาษาไทย-อังกฤษเร็วใน 3 วินาที:** เปิด Extension `pg_trgm` และสร้าง GIN Index (`idx_items_name_trgm`) บน `items.name` ควบคู่กับ Partial Index (`where deleted_at is null`)
- **Soft Delete รองรับ Undo Snackbar:** การลบรายการจะอัปเดต `deleted_at = now()` เพื่อให้กด Undo กู้คืนได้ทันที และตั้ง Scheduled Job ลบถาวรพร้อมไฟล์รูปใน Storage หลังผ่านไป 30 วัน
- **Smart Dead Stock Engine:** ใช้ `last_verified_at` ร่วมกับ `frequency in ('ใช้นานๆ ครั้ง', 'ตามฤดูกาล / สำรอง')` เพื่อไม่ให้เตือนผิดกับของที่ใช้ประจำแต่เจ้าของจำที่เก็บได้เอง

## 2.3 โครงสร้าง SQL หลักและ RLS Pattern (Supabase PostgreSQL)

```sql
create extension if not exists pg_trgm;

-- Relational Hierarchy & Core Items (ย่อเฉพาะคอลัมน์หลัก)
create table public.households (
  id uuid primary key default gen_random_uuid(),
  name text not null default 'บ้านของฉัน',
  created_by uuid references auth.users(id) not null,
  created_at timestamptz not null default now()
);
create table public.household_members (
  household_id uuid references public.households(id) on delete cascade,
  user_id uuid references auth.users(id) on delete cascade,
  role text not null default 'member' check (role in ('owner','admin','member')),
  primary key (household_id, user_id)
);
create table public.rooms (
  id uuid primary key default gen_random_uuid(),
  household_id uuid references public.households(id) on delete cascade not null,
  name text not null, floorplan_config jsonb default '{}'::jsonb
);
create table public.zones (
  id uuid primary key default gen_random_uuid(),
  household_id uuid references public.households(id) on delete cascade not null,
  room_id uuid references public.rooms(id) on delete cascade not null,
  name text not null, pos_x numeric, pos_y numeric, width numeric, height numeric
);
create table public.containers (
  id uuid primary key default gen_random_uuid(),
  household_id uuid references public.households(id) on delete cascade not null,
  zone_id uuid references public.zones(id) on delete cascade not null,
  name text not null, short_code text,
  qr_token uuid not null unique default gen_random_uuid(),
  unique (household_id, short_code)
);
create table public.items (
  id uuid primary key default gen_random_uuid(),
  household_id uuid references public.households(id) on delete cascade not null,
  room_id uuid references public.rooms(id) on delete set null,
  zone_id uuid references public.zones(id) on delete set null,
  container_id uuid references public.containers(id) on delete set null,
  name text not null, category text not null default 'ของใช้ทั่วไป',
  frequency text not null default 'ใช้สัปดาห์ละครั้ง',
  space_method text, note text, quantity int not null default 1,
  image_path text, expiry_date date, warranty_until date,
  last_verified_at timestamptz not null default now(),
  status text not null default 'stored',
  borrowed_by uuid references auth.users(id), borrowed_at timestamptz,
  deleted_at timestamptz, created_at timestamptz not null default now()
);

-- RLS Helper Function (บังคับใช้กับทุกตารางข้อมูลในบ้าน)
create or replace function public.is_household_member(hid uuid)
returns boolean language sql security definer stable as $$
  select exists (
    select 1 from public.household_members
    where household_id = hid and user_id = auth.uid()
  );
$$;
alter table public.items enable row level security;
create policy "Members manage household items" on public.items
  for all using (public.is_household_member(household_id))
  with check (public.is_household_member(household_id));
```

# 3. ข้อกำหนด API และสัญญาข้อมูล (API Specification)

## 3.1 รายการ API Endpoints ที่ต้องพัฒนา

| Method & Endpoint | หน้าที่การทำงาน | สิทธิ์ / ข้อจำกัด (Security & Rate Limit) |
| :--- | :--- | :--- |
| **POST** /api/uploads/presign | ขอ Signed Upload URL เข้า Private Bucket | Auth + ตรวจ MIME (jpeg/png/webp), Size ≤ 2MB |
| **GET** /api/items | ค้นหา/กรองรายการสิ่งของ (รองรับ q, room, freq) | Auth + RLS (Pagination ≤ 50 รายการ/หน้า) |
| **POST** /api/items | บันทึกสิ่งของใหม่เข้าพิกัดจัดเก็บ | Auth + RLS + Pydantic Validation |
| **PATCH** /api/items/:id | แก้ไขข้อมูล ย้ายพิกัด หรืออัปเดตสถานะยืม-คืน | Auth + RLS ตรวจ household_id |
| **DELETE** /api/items/:id | Soft Delete (deleted_at = now()) | Auth + RLS (ใช้คู่ POST /api/items/:id/restore) |
| **GET** /api/containers/peek | ดูรายการของในกล่องผ่าน qr_token หรือ short_code | Auth + RLS (ป้องกัน IDOR ข้ามบ้าน) |
| **POST** /api/ai/scan-items | สแกนรูปจากคิว (Single / Batch Box) ด้วย Vision AI | Auth + Rate Limit (30 ครั้ง/ชม./บ้าน) |
| **POST** /api/ai/queue/:id/import | ยืนยันนำเข้ารายการจาก Review Queue ลง items | Auth + RLS + Transaction |
| **POST** /api/ai/analyze-room | ส่งภาพห้อง 3 มุมวิเคราะห์ Clutter Score & แผน 5 ขั้น | Auth + Rate Limit (10 ครั้ง/วัน/บ้าน) |

## 3.2 Model-Agnostic AI Proxy Contract (Structured JSON Output)

API ฝั่ง AI Proxy ต้องกำหนดชื่อโมเดลผ่าน Environment Variable (เช่น `AI_VISION_MODEL=gemini-2.5-flash`) และบังคับให้โมเดลตอบกลับเป็น JSON Schema ที่ตรวจสอบด้วย **Pydantic** ก่อนส่งให้ Client เสมอ:

```json
// Response ตัวอย่างจาก POST /api/ai/scan-items (mode: "batch_box")
{
  "queue_id": "9f2a1c40-...",
  "model_used": "gemini-2.5-flash",
  "extracted_items": [
    {
      "name": "สายชาร์จ USB-C 2 เมตร",
      "category": "อุปกรณ์อิเล็กทรอนิกส์และสายไฟ",
      "suggested_frequency": "ใช้สัปดาห์ละครั้ง",
      "suggested_space_method": "ม้วนเก็บหรือรัดสายแยกซองซิปล็อก",
      "confidence": 0.94
    }
  ]
}
```

# 4. มาตรฐานการเขียนโค้ดอย่างปลอดภัย (Secure Coding Guidelines)

## 4.1 Authentication, Authorization & Multi-Tenant Isolation

- **Defense-in-Depth ด้วย Supabase RLS:** เปิดใช้งาน RLS (`ENABLE ROW LEVEL SECURITY`) บนทุกตารางตั้งแต่สร้าง Migration แรก ห้ามปิด RLS เพื่อความสะดวกตอนพัฒนา และตรวจสอบสิทธิ์สมาชิกบ้านซ้ำใน API Route ทุกครั้งที่มีการแก้ไขหรือเรียก AI
- **ห้ามเปิดเผย `service_role` Key ฝั่ง Client:** โค้ด Frontend ใช้ได้เฉพาะ `NEXT_PUBLIC_SUPABASE_ANON_KEY` เท่านั้น ส่วน `SUPABASE_SERVICE_ROLE_KEY` และ `GEMINI_API_KEY` ใช้เฉพาะใน Server Route / Edge Function และห้าม Commit ลง Git (ใช้ `.env.local` + `.gitignore` และ Secret Manager บน Production)
- **ป้องกัน IDOR บน QR Code:** ใช้ `qr_token` แบบ UUID v4 แทนเลขลำดับ (Auto-increment ID) และ Endpoint `/api/containers/peek` ต้องยืนยันตัวตนและตรวจสอบว่าผู้ใช้เป็นสมาชิกของ `household_id` เจ้าของกล่องนั้นเท่านั้น

## 4.2 File Upload, Image Privacy & Storage Security

- **ตรวจไฟล์ระดับ Magic Bytes และบล็อก SVG:** ฝั่ง Server ต้องตรวจ Content-Type และ Magic Bytes อนุญาตเฉพาะ `image/jpeg`, `image/png`, `image/webp` เท่านั้น **ห้ามอนุญาต `image/svg+xml`** เพื่อป้องกัน Stored XSS ที่แฝง JavaScript ในไฟล์ SVG
- **ลบ EXIF / GPS Metadata อัตโนมัติ:** การ Re-encode ภาพผ่าน HTML5 Canvas ก่อนอัปโหลดช่วยตัดข้อมูลพิกัด GPS และรุ่นกล้องออกจากไฟล์ภาพ ป้องกันการรั่วไหลของที่อยู่บ้านผู้ใช้
- **Private Bucket + Short-Lived Signed URL:** ตั้งค่า Storage Bucket เป็น Private 100% ตั้ง Storage Policy ตรวจสิทธิ์จากโฟลเดอร์แรก (`storage.foldername(name)[1] = household_id`) และแจก Signed URL ที่มีอายุสั้น (15–60 นาที) สำหรับแสดงภาพบนหน้าเว็บ

## 4.3 AI Proxy Security, Input Validation & OWASP Baseline

- **Schema Validation ทุกจุดเข้าออก (Zod):** ตรวจสอบ Input จากผู้ใช้และ Output JSON จาก Vision AI ด้วย Pydantic Schema ทุก Endpoint เพื่อป้องกัน Malformed Payload, Type Confusion และ Prompt Injection ที่พยายามเปลี่ยนโครงสร้างข้อมูล
- **AI Cost & Abuse Control:** บังคับใช้ Rate Limiting (เช่น Upstash Redis / Supabase Table Counter) แยกตาม `household_id` และจำกัดขนาดรูปก่อนส่งเข้า AI Proxy (สูงสุด 2MB / 3 รูปต่อคำขอ Room Analyzer)
- **ป้องกัน XSS, SQL Injection และ Security Headers:** ใช้ Parameterized Queries ผ่าน Supabase SDK เท่านั้น ห้ามใช้ `dangerouslySetInnerHTML` แสดงชื่อสิ่งของหรือข้อความจาก AI และกำหนด HTTP Security Headers ผ่าน FastAPI Security Middleware ได้แก่ `Content-Security-Policy (CSP)`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` และ `Strict-Transport-Security (HSTS)`
- **ความสอดคล้องด้านข้อมูลส่วนบุคคล (PDPA):** ไม่ส่งข้อมูลระบุตัวตน (ชื่อผู้ใช้ อีเมล ที่อยู่) เข้าไปใน Prompt ของ Vision AI และจัดทำฟังก์ชัน Export ข้อมูล รวมถึง Hard Delete ลบข้อมูลและไฟล์รูปทั้งหมดเมื่อผู้ใช้ขอลบบัญชี

# 5. รายการตรวจสอบความปลอดภัยก่อนขึ้นแต่ละระยะ (Security Gate Checklist)

| จุดตรวจ (Security Gate) | รายการตรวจสอบบังคับก่อนผ่าน (Mandatory Verification) | ผู้รับผิดชอบ |
| :--- | :--- | :---: |
| **Pre-Commit / CI** | สแกน Secret Leak (`gitleaks`), ตรวจ Dependency Vulnerability (`npm audit`), บังคับ TypeScript Strict + Zod | Dev / CI |
| **ก่อนขึ้น Alpha (Phase 1)** | ทดสอบ RLS แยกข้อมูลข้ามบ้าน (Cross-Tenant Test), ตรวจ Private Storage Policy, ทดสอบบล็อกไฟล์ SVG/ไฟล์เกิน 2MB | Dev + QA/PM |
| **ก่อนขึ้น Closed Beta (Phase 2)** | ทดสอบ Rate Limit & Daily Quota ของ AI Proxy, ตรวจ Security Headers (CSP/HSTS), ทดสอบ EXIF Strip จากมือถือ | Dev + PM |
| **ก่อน Commercial Launch (Phase 3–4)** | ทดสอบสิทธิ์ Multi-User (Owner vs Member), ตรวจ Webhook Signature ของ LINE API, ทดสอบ Hard Delete ตาม PDPA | QA + PM |
