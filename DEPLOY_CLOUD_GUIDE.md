# คู่มือขึ้น Cloud HTTPS ถาวร — AI SmartHome v4.2.0 (Phase 4C)

คู่มือนี้ใช้สำหรับนำแอป **บ้านของฉัน (AI SmartHome)** ขึ้นโฮสต์ถาวรพร้อมลิงก์ `https://` เพื่อให้ทุกคนในบ้านเปิดจากมือถือและสแกน QR ข้างกล่องได้ตลอด 24 ชั่วโมง โดยไม่ต้องเปิดคอมพิวเตอร์ PC ทิ้งไว้

---

## ขั้นตอนที่ 1: นำโค้ดขึ้น GitHub (Private Repository)

1. แตกไฟล์ `AI_SmartHome_v4.2_Phase4C_CloudReady.zip` ทับโฟลเดอร์ `C:\Project\AI_SmartHome`
2. ตรวจสอบให้แน่ใจว่ามีไฟล์ `.gitignore` อยู่ในโฟลเดอร์แล้ว (ไฟล์นี้กันไม่ให้ `.env`, `venv/`, `data/`, `logs/` ถูกอัปโหลดขึ้น GitHub)
3. สร้าง **Private Repository** ใหม่บน GitHub (เช่นชื่อ `ai-smarthome`)
4. เปิด PowerShell หรือ Command Prompt ใน `C:\Project\AI_SmartHome` แล้วรัน:
   ```bash
   git init
   git add .
   git status
   ```
   > **เช็กความปลอดภัยก่อน commit**: ตรวจใน `git status` ว่า **ไม่มี** ไฟล์ `.env` อยู่ในรายการที่จะอัปโหลด
5. จากนั้นรันคำสั่งส่งขึ้น GitHub:
   ```bash
   git commit -m "AI SmartHome v4.2.0 Cloud Ready"
   git branch -M main
   git remote add origin https://github.com/<USERNAME>/ai-smarthome.git
   git push -u origin main
   ```

---

## ขั้นตอนที่ 2: เลือกขึ้น Cloud (Render หรือ Railway)

### ตัวเลือก A: Render (แนะนำสำหรับเริ่มต้น — มี Free Plan, Region Singapore ใกล้ไทย)
1. สมัคร/เข้าสู่ระบบที่ [render.com](https://render.com) ด้วย GitHub
2. กด **New +** > **Blueprint** แล้วเลือก Repository `ai-smarthome` (ระบบจะอ่านไฟล์ `render.yaml` ให้อัตโนมัติ)
3. กรอก **Environment Variables** ที่ยังว่างอยู่ (คัดลอกจากไฟล์ `.env` บนเครื่อง PC):
   - `SUPABASE_URL`
   - `SUPABASE_ANON_KEY`
   - `SUPABASE_SERVICE_ROLE_KEY`
   - `DEFAULT_HOUSEHOLD_ID`
   - `GEMINI_API_KEY`
   - `PUBLIC_BASE_URL` (เว้นไว้ก่อน หรือใส่หลังได้ลิงก์ `https://ai-smarthome-xxxx.onrender.com`)
4. กด **Apply** และรอ Build ประมาณ 2–3 นาทีจนขึ้นสถานะ **Live**
5. เมื่อได้ลิงก์ถาวรแล้ว (เช่น `https://ai-smarthome-xxxx.onrender.com`) ให้เข้าไปที่ **Environment** ของ Service นั้น แล้วอัปเดตค่า `PUBLIC_BASE_URL` ให้ตรงกับลิงก์ถาวร (ไม่ต้องมี `/` ปิดท้าย) เพื่อให้ QR Code ข้างกล่องชี้ไปที่ลิงก์ถาวรนี้

> **หมายเหตุ Free Plan ของ Render**: หากไม่มีคนใช้งานเกิน 15 นาที เซิร์ฟเวอร์จะหลับ (Spin down) และตอนเปิดครั้งแรกจะรอตื่นประมาณ 20–40 วินาที หากต้องการให้ตื่นทันทีตลอด 24 ชม. สามารถอัปเกรดเป็น Starter ($7/เดือน) หรือใช้ Railway แทนได้ครับ

---

### ตัวเลือก B: Railway (เร็ว ไม่หลับ, ใช้ไฟล์ `railway.toml` + `Dockerfile` อัตโนมัติ)
1. สมัคร/เข้าสู่ระบบที่ [railway.app](https://railway.app) ด้วย GitHub
2. กด **New Project** > **Deploy from GitHub Repo** > เลือก `ai-smarthome`
3. เข้าไปที่แท็บ **Variables** แล้วเพิ่ม Environment Variables ชุดเดียวกับไฟล์ `.env`:
   - `APP_ENV=production`
   - `APP_SECRET_KEY=<สุ่มข้อความยาวๆ 32 ตัวขึ้นไป>`
   - `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET=home-assets`, `DEFAULT_HOUSEHOLD_ID`
   - `GEMINI_API_KEY`
   - `AI_VISION_MODEL=gemini-3.5-flash-lite`
   - `AI_DEEP_VISION_MODEL=gemini-3.8-flash`
   - `AI_IMAGE_MODEL=gemini-nano-banana-2.1`
   - `AI_DAILY_QUOTA_PER_HOUSEHOLD=50`
   - `AI_MAKEOVER_DAILY_LIMIT=5`
4. เข้าไปที่แท็บ **Settings** > **Networking** > กด **Generate Domain** เพื่อรับลิงก์ `https://xxxx.up.railway.app`
5. นำลิงก์ที่ได้ไปใส่ในตัวแปร `PUBLIC_BASE_URL` (ไม่ต้องมี `/` ปิดท้าย) แล้ว Redeploy 1 รอบ

---

## ขั้นตอนที่ 3: อัปเดต Supabase URL Configuration + ติดตั้งบนมือถือ

1. เปิด **Supabase Dashboard** > **Authentication** > **URL Configuration**:
   - เปลี่ยน **Site URL** เป็นลิงก์ HTTPS ถาวรที่ได้ (เช่น `https://ai-smarthome-xxxx.onrender.com`)
   - กด **Save**
2. ทดสอบเปิดลิงก์ HTTPS ถาวรบนมือถือ:
   - ล็อกอินด้วยอีเมล+รหัสผ่านของคุณ (ข้อมูลเดิมจาก Supabase จะขึ้นมาครบทั้งหมดทันที!)
   - กด **Add to Home Screen** (iOS: ปุ่ม Share > เพิ่มไปยังหน้าจอโฮม / Android: เมนู 3 จุด > ติดตั้งแอป)
   - ทดสอบเปิดกล้องสแกน QR ข้างกล่องสดๆ ผ่าน HTTPS ถาวร
   - ส่งลิงก์ + รหัสเชิญ 6 หลัก (`Invite Code`) ให้คนในครอบครัวสมัครสมาชิกและใช้งานร่วมกันได้เลยครับ
