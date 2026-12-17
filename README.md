# AI SmartHome — Smart Home Organization Web App

ระบบจัดระเบียบสิ่งของในบ้านอัจฉริยะ (Web-First Edition) พัฒนาด้วย **Python (FastAPI) + Supabase (PostgreSQL/Storage/Auth) + Vision AI (Gemini Flash)** เพื่อบันทึกพิกัดสิ่งของแบบลดแรงเสียดทานด้วย Bulk Photo Upload, วิเคราะห์ห้องรก 3 มุม และค้นหาพิกัดของได้ภายใน 3 วินาที

## โครงสร้างโฟลเดอร์โครงการ

```text
C:\Project\AI_SmartHome\
├── README.md                                  # คู่มือภาพรวมและวิธีเริ่มต้นโปรเจกต์
├── .env.example                               # ตัวอย่างตัวแปรระบบ (ห้าม Commit ไฟล์ .env จริง)
├── .gitignore                                 # ป้องกันไฟล์ความลับและไฟล์ชั่วคราวเข้า Git
├── requirements.txt                           # Python Packages หลักสำหรับรันระบบ
├── requirements-dev.txt                       # เครื่องมือ Dev & Security Gate
└── Doc/
    ├── 01_Roadmap_v3_WebFirst.md              # แผนงานการพัฒนา v3.0 (Web-First)
    ├── 02_System_Design_and_Security_Python.md # เอกสารออกแบบ Database, API และ Secure Coding (Python/FastAPI)
    ├── 03_Tools_and_Development_Setup.md      # เครื่องมือที่ต้องติดตั้งและขั้นตอนการพัฒนา
    ├── 04_Supabase_Migration_v1.sql           # สคริปต์สร้างตาราง, Indexes และ RLS บน Supabase
    ├── แผนงานการพัฒนาแอปพลิเคชันจัดระเบียบบ้านอัจฉริยะ_v3_WebFirst.docx
    └── เอกสารออกแบบระบบ_Smart_Home_Organization_WebApp_v1.0.docx
```

## การติดตั้งและเริ่มต้นใช้งาน (Quick Start — Windows)

```powershell
# 1. เข้าไปที่โฟลเดอร์โครงการ
cd C:\Project\AI_SmartHome

# 2. สร้างและเปิดใช้งาน Python Virtual Environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# 3. ติดตั้งแพ็กเกจหลักและเครื่องมือ Security
pip install -r requirements.txt
pip install -r requirements-dev.txt

# 4. สร้างไฟล์ .env จากตัวอย่างและกรอกค่า Key จริง
copy .env.example .env

# 5. รันสคริปต์ฐานข้อมูลใน Supabase SQL Editor
# เปิดไฟล์ Doc\04_Supabase_Migration_v1.sql แล้วสั่ง Run ใน Supabase Dashboard
```

## เอกสารอ้างอิงในโฟลเดอร์ `Doc/`

- **แผนงานพัฒนา (Roadmap):** `Doc/01_Roadmap_v3_WebFirst.md`
- **สถาปัตยกรรม, API และความปลอดภัย:** `Doc/02_System_Design_and_Security_Python.md`
- **เครื่องมือและขั้นตอนการพัฒนา:** `Doc/03_Tools_and_Development_Setup.md`
- **สคริปต์ฐานข้อมูล Supabase:** `Doc/04_Supabase_Migration_v1.sql`
