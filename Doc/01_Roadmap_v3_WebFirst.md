# แผนงานการพัฒนาแอปพลิเคชันจัดระเบียบบ้านอัจฉริยะ (v3.0 — Web-First Edition)

แผนงานฉบับ v3.0 ปรับยุทธศาสตร์การพัฒนาเป็น **Web-First** โดยต่อยอดจากต้นแบบระยะที่ 0 (HTML/CSS/JS) สู่ Web Application ที่รองรับการนำรูปภาพเข้าระบบเป็นชุด (Bulk Photo Import) พร้อมหน้าเว็บที่เปิดใช้งานผ่านเบราว์เซอร์มือถือได้ทันที และชะลอการพัฒนา Native Mobile App ออกไปเป็นระยะทางเลือกในอนาคต เพื่อลดเวลาพัฒนาลงเหลือ 24 สัปดาห์และพิสูจน์คุณค่าการใช้งานจริงให้เร็วที่สุด

# 1. สรุปการปรับเปลี่ยนสำคัญสู่แนวทาง Web-First (Key Revisions)

| หัวข้อ | แผนงาน v2.0 (Mobile-First) | แผนงาน v3.0 (Web-First Edition) |
| :--- | :--- | :--- |
| แพลตฟอร์มหลัก | Native App (Flutter / React Native) | **Responsive Web / PWA** (React/Next.js); ชะลอ Native เป็น Phase 5 |
| นำรูปเข้าและบีบอัด | Native Image Library ทีละรูป | อัปเกรด **HTML5 Canvas** (2 ความละเอียด) + **Bulk Drag-and-Drop** |
| การใช้งานบนมือถือ | ติดตั้ง Native Mobile App | **Mobile Web Quick-Capture** ถ่ายเข้าคิว, ค้นหา และสแกน QR ผ่านเว็บ |
| ฐานข้อมูลและไฟล์ | SQLite / WatermelonDB + Cloud Sync | **Supabase PostgreSQL** + **IndexedDB** แคช + Object Storage |
| ช่องทางแจ้งเตือน | Mobile Push Notifications | **Email Digest / LINE Messaging API** (เลี่ยงข้อจำกัด Web Push iOS) |
| กรอบเวลาพัฒนา | 30 สัปดาห์ (Phase 1–4) | กระชับลงเหลือ **24 สัปดาห์** (Phase 1–4) |

# 2. ภาพรวมการแบ่งระยะการพัฒนา (Web-First Roadmap Overview)

| ระยะ (Phase) | กรอบเวลา | โฟกัสหลัก (Web-First) | ผลลัพธ์สำคัญ (Milestone) |
| :--- | :---: | :--- | :--- |
| **Phase 0** | เสร็จสิ้นแล้ว | Working Prototype & UX Validation | ตรรกะ Space Advisor, Canvas Engine, 3-Angle Guide |
| **Phase 1** | สัปดาห์ที่ 1–5 | Core Web App, Relational DB & Bulk AI Upload | Search-First Web, Bulk Upload + AI Queue, Dual Label |
| **Phase 2** | สัปดาห์ที่ 6–10 | Real 3-Angle Room Analyzer & Mobile Web Capture | วิเคราะห์ห้อง 3 มุมจริง, Review Checklist, Web QR Scan |
| **Phase 3** | สัปดาห์ที่ 11–16 | Lifecycle & Decluttering (Email/LINE Alerts) | แจ้งเตือนหมดอายุผ่าน Email/LINE, Smart Dead Stock |
| **Phase 4** | สัปดาห์ที่ 17–24 | Household Multi-User & 2D Interactive Floorplan | แชร์ข้อมูลครอบครัว Real-time, ผังห้อง 2D บนจอเว็บ |
| **Phase 5** | ทางเลือก (อนาคต) | Native Mobile App (iOS / Android) | พัฒนาเมื่อมีฐานผู้ใช้จริงและต้องการฟีเจอร์ระดับ OS |

# 3. แผนการพัฒนารายระยะ (Phased Breakdown)

## ระยะที่ 0: ต้นแบบการทำงานและสินทรัพย์ที่นำไปต่อยอด (Phase 0: Working Prototype Assets)

**สถานะ:** เสร็จสมบูรณ์แล้ว (Ready for Web Production Porting) — การเลือกแนวทาง Web-First ทำให้สามารถนำโค้ดและตรรกะจาก Prototype มาต่อยอดได้สูงที่สุด

- **องค์ประกอบที่นำมาต่อยอดได้ทันที (Direct Web Reuse):** โมดูลย่อขนาดภาพด้วย **HTML5 Canvas** (อัปเกรดเพิ่มการรักษา Aspect Ratio และรองรับ 2 ความละเอียด), ตรรกะ **Heuristics Space Advisor** แบบ Zero-Latency, ไกด์ไลน์ถ่ายภาพห้อง 3 มุม และโครงสร้างรายงาน Clutter Score + 5-Step Action Plan
- **ส่วนที่อัปเกรดสู่ระดับโปรดักชัน (Production Upgrades):** เปลี่ยนจาก LocalStorage เป็น **Supabase PostgreSQL + IndexedDB**, ปรับข้อมูลพิกัดจากข้อความอิสระเป็น Relational Schema และปรับเลย์เอาต์จากฟอร์มอยู่ด้านบนเป็น **Search-First Dashboard**

## ระยะที่ 1: Web App หลัก, ฐานข้อมูลเชิงสัมพันธ์ และ Bulk AI Upload (Phase 1)

**กรอบเวลาเป้าหมาย:** สัปดาห์ที่ 1–5 | **เป้าหมายหลัก:** สร้าง Web Application ที่ค้นหาของได้ใน 3 วินาที และลดแรงเสียดทานในการนำรูปภาพจำนวนมากเข้าระบบด้วย Bulk Upload และ Vision AI

### สถาปัตยกรรมระบบและฐานข้อมูล (Web Architecture & Data Model)

- **Web Stack & Caching:** พัฒนาด้วย **React / Next.js + Tailwind CSS** ใช้ **IndexedDB (Dexie.js)** แคชข้อมูลฝั่งเบราว์เซอร์ให้ค้นหาได้รวดเร็วแม้สัญญาณอินเทอร์เน็ตช้า และเก็บไฟล์รูปภาพที่บีบอัดแล้วบน **Cloudflare R2 / Supabase Storage** (ไม่เก็บ Base64 ลงฐานข้อมูล)
- **Relational Database Schema:** ออกแบบฐานข้อมูลบน Supabase PostgreSQL เป็นลำดับชั้นจริง **Room → Zone/Furniture → Container (ผูก Box/QR ID) → Item** เพื่อรองรับการพิมพ์ป้าย QR Code และผังห้อง 2D ในระยะถัดไป
- **Model-Agnostic AI Proxy Gateway:** ติดตั้ง API Route / Edge Function ฝั่ง Server เพื่อซ่อน API Key และสามารถสลับรุ่นโมเดลตระกูล Gemini Flash รุ่นล่าสุดผ่านตัวแปรระบบได้ทันที

### แนวทาง UX/UI และฟีเจอร์หลัก (Web UX & Core Features)

- **Search-First Dashboard & Progressive Disclosure:** หน้าแรกเน้นช่องค้นหา ตัวกรองห้อง/หมวดหมู่ และรายการสิ่งของทันที ฟอร์มเพิ่มของแสดงเฉพาะ 3 ฟิลด์หลัก (`รูปถ่าย → ชื่อ → พิกัด`) ที่เหลือซ่อนในแถบขยาย พร้อม **Confirmation Dialog และ Undo Snackbar** ทุกการลบ
- **Bulk Drag-and-Drop + AI Review Queue:** รองรับการลากรูปหลายสิบรูปจากคอมพิวเตอร์หรือโฟลเดอร์ที่ซิงค์จาก Google Photos/iCloud วางครั้งเดียว ระบบย่อภาพที่ **512–768px** ส่งเข้าคิว Vision AI วิเคราะห์ชื่อ หมวดหมู่ และวิธีเก็บ แล้วแสดงเป็นตาราง **Review Queue** ให้ผู้ใช้ตรวจแก้และกดยืนยันเข้าฐานข้อมูลพร้อมกัน (รองรับทั้ง Single-Item และ Batch Scan ในกล่องเดียว)
- **Dual Labeling System (Web Print & Manual Code):** สร้างแผ่นสติกเกอร์ **QR Code ประจำกล่อง** เพื่อสั่งพิมพ์เป็น PDF/A4 จากหน้าเว็บได้ทันที ควบคู่กับการรองรับ **รหัสสั้นเขียนมือบนเทปกาว** (เช่น `A-01`, `B-02`) สำหรับบ้านที่ไม่มีเครื่องพิมพ์

**เกณฑ์วัดผลสำเร็จ (Milestone Deliverable):** ผู้ใช้สามารถลากรูปเข้าเว็บเป็นชุดให้ AI เติมข้อมูลและยืนยันผ่าน Review Queue ได้รวดเร็ว ค้นหาพิกัดสิ่งของเจอภายใน 3 วินาที และสั่งพิมพ์ป้าย QR Code ประจำกล่องจากหน้าเว็บได้สมบูรณ์

## ระยะที่ 2: การวิเคราะห์ห้อง 3 มุมด้วย Vision AI จริง และ Mobile Web Capture (Phase 2)

**กรอบเวลาเป้าหมาย:** สัปดาห์ที่ 6–10 | **เป้าหมายหลัก:** เชื่อมต่อ Vision AI จริงสำหรับวิเคราะห์ห้อง 3 มุม และอุดช่องว่างการย้ายรูปจากมือถือเข้าคอมด้วยหน้า Mobile Web Quick-Capture

- **Dual-Resolution Room Image Pipeline:** อัปเกรด Canvas Compression สำหรับภาพห้อง 3 มุมเป็น **1024–1280px** พร้อมรักษาสัดส่วนภาพแนวตั้ง/แนวนอนอัตโนมัติ เพื่อให้ Vision AI แยกแยะวัตถุขนาดเล็กในภาพมุมกว้างได้อย่างแม่นยำ
- **Real 3-Angle Room Analyzer + Review Checklist:** ส่งภาพห้อง 3 มุมจริงเข้า AI Proxy เพื่อประเมิน Clutter Score ระบุจุดอับ (Hotspots) และสร้างแผน 5 ขั้นตอน พร้อมหน้า **Review Checklist** ให้ผู้ใช้ติ๊กเลือกสิ่งของที่ AI สกัดได้และปรับพิกัดก่อนกดนำเข้าฐานข้อมูลจริง
- **Mobile Web Quick-Capture & Web QR Scanner (PWA):** พัฒนาหน้าเว็บโหมดมือถือ (เปิดผ่าน Safari/Chrome โดยไม่ต้องลงแอป) ที่เรียกกล้องหลัง (`capture="environment"`) ถ่ายรูปส่งเข้าคิว Cloud รอจัดระเบียบบนจอคอมได้ทันที และสแกน QR หน้ากล่องผ่านกล้องเว็บ (`html5-qrcode`) เพื่อเปิดดูของข้างในได้ทันที

**เกณฑ์วัดผลสำเร็จ (Milestone Deliverable):** ผู้ใช้ถ่ายรูปจากเบราว์เซอร์มือถือส่งเข้าคิวเว็บได้โดยไม่ต้องส่งไฟล์ผ่านแอปแชต วิเคราะห์ห้องจริง 3 มุมพร้อมสกัดรายการผ่าน Review Checklist ได้แม่นยำ และสแกน QR หน้ากล่องผ่านเว็บมือถือได้ทันที

## ระยะที่ 3: วงจรชีวิตสิ่งของและเครื่องมือคัดทิ้ง (Phase 3)

**กรอบเวลาเป้าหมาย:** สัปดาห์ที่ 11–16 | **เป้าหมายหลัก:** สร้างแรงจูงใจให้กลับมาใช้งานซ้ำผ่านระบบแจ้งเตือนที่เหมาะกับ Web-First และเครื่องมือคัดแยกของไม่จำเป็น

- **Expiry & Warranty Tracker (Email / LINE Alerts):** บันทึกวันหมดอายุของยา อาหาร เครื่องสำอาง และระยะรับประกัน พร้อมส่งแจ้งเตือนล่วงหน้าผ่าน **Email Digest รายสัปดาห์** หรือ **LINE Messaging API** แทน Mobile Push เพื่อให้แจ้งเตือนถึงผู้ใช้ได้อย่างเสถียรทั้ง iOS และ Android
- **Smart "Untouched" Filter (Dead Stock Engine):** คัดกรองสิ่งของที่ไม่ได้อัปเดตเกิน 6 เดือนและ 1 ปี โดย **จำกัดเงื่อนไขเฉพาะกลุ่มความถี่ "ใช้นานๆ ครั้ง / ตามฤดูกาล"** พร้อมปุ่มยืนยันสถานะ เพื่อป้องกันการเตือนผิดกับของที่ใช้ประจำแต่เจ้าของจำที่เก็บได้เอง
- **Quick-Action Declutter & Export:** หน้าจอช่วยคัดแยกสถานะ (เก็บต่อ / บริจาค / ขายมือสอง / ทิ้ง) พร้อมส่งออกรายการเป็นไฟล์หรือข้อความสำหรับนำไปบริจาค/ประกาศขาย
- **Pre-Shopping Web Check:** หน้าค้นหาด่วนแบบโหลดเร็วสำหรับเปิดดูบนเบราว์เซอร์มือถือขณะเดินห้าง เพื่อตรวจของที่มีอยู่และป้องกันการซื้อซ้ำ

**เกณฑ์วัดผลสำเร็จ (Milestone Deliverable):** ระบบแจ้งเตือนวันหมดอายุผ่าน Email/LINE ทำงานตรงเวลา คัดกรอง Dead Stock ได้แม่นยำ และช่วยให้ผู้ใช้ปลดปล่อยพื้นที่ได้เฉลี่ยอย่างน้อย 1 โซนต่อเดือน

## ระยะที่ 4: การแชร์ในครอบครัวและผังห้อง 2D เชิงพื้นที่ (Phase 4)

**กรอบเวลาเป้าหมาย:** สัปดาห์ที่ 17–24 | **เป้าหมายหลัก:** ยกระดับสู่การใช้งานร่วมกันทั้งครอบครัว และใช้จุดแข็งของหน้าจอคอมพิวเตอร์ในการจัดการผังห้องแบบ 2D

- **Household Multi-User Access:** สร้างพื้นที่ส่วนกลางของบ้าน (Shared Workspace) พร้อมระบบ Authentication และซิงค์ข้อมูลแบบ Real-time ผ่าน Supabase Realtime ให้สมาชิกทุกคนค้นหาและอัปเดตพิกัดร่วมกันได้
- **1-Tap Borrow & Return Log:** แจ้งสถานะ "กำลังใช้งานโดย [ชื่อสมาชิก]" ได้ใน 1 คลิกผ่านการสแกน QR บนเว็บมือถือหรือกดปุ่มลัดบนการ์ดสินค้า พร้อมแจ้งเตือนคืนของ
- **Interactive 2D Floorplan (Web Advantage):** เครื่องมือวาดและจัดวางผังห้อง ตู้ และชั้นวางบนหน้าจอเว็บ (ลากวางง่ายกว่าบนมือถือมาก) ที่ผูกตรงกับ Relational Schema (`Room → Zone → Container`) สามารถคลิกที่รูปตู้เพื่อเปิดดูรายการกล่องและของด้านในได้ทันที
- **Space Recovery Stats (Gamification):** สรุปสถิติพื้นที่ที่กู้คืนได้ จำนวนของที่คัดแยกสำเร็จ และภาพเปรียบเทียบ Before-After ของแต่ละห้อง

**เกณฑ์วัดผลสำเร็จ (Milestone Deliverable):** สมาชิก 2 คนขึ้นไปใช้งานร่วมกันได้แบบ Real-time (Zero Data Conflict) และสามารถจัดวาง/คลิกดูสิ่งของในตู้ผ่านผังห้อง 2D บนเว็บได้อย่างราบรื่น

# 4. การเปรียบเทียบสถานะ: Prototype สู่ Production Web App (Evolution Matrix)

| องค์ประกอบ | สถานะใน Prototype (Phase 0) | แผนการพัฒนาสู่ Production (v3.0 Web-First) |
| :--- | :--- | :--- |
| ส่วนต่อประสาน (UI/UX) | เว็บหน้าเดียว ฟอร์มบันทึกอยู่ด้านบน ค้นหาอยู่ด้านล่าง | **Search-First Web Dashboard** + Bulk Upload + หน้า **Mobile Web Quick-Capture** |
| โครงสร้างข้อมูล | LocalStorage แบบข้อความอิสระ (Free-text) | **Supabase PostgreSQL** (Relational Schema) + **IndexedDB** แคช + Object Storage |
| การประมวลผลภาพ | HTML5 Canvas ย่อตายตัว 320px (และ 180×120px) | อัปเกรด Canvas Engine รักษา Aspect Ratio แยก 2 ระดับ (**512–768px** / **1024–1280px**) |
| การสแกนสิ่งของ AI | จำลอง Mock Presets ทีละชิ้น | Model-Agnostic AI Proxy รองรับ **Bulk Upload Queue** และ **Batch Scan** ตั้งแต่ Phase 1 |
| การวิเคราะห์ห้อง 3 มุม | จำลองแผน 5 ขั้นตอนและนำเข้าฐานข้อมูลทันที | Vision AI จริงความละเอียดสูง พร้อมหน้า **Review Checklist** ให้ติ๊กเลือกก่อนบันทึก |
| การระบุพิกัดและแจ้งเตือน | พิมพ์ชื่อกล่องเป็นข้อความ / ยังไม่มีแจ้งเตือน | **Dual Labeling** (พิมพ์ QR / รหัสสั้น) + สแกนผ่านเว็บมือถือ + แจ้งเตือนผ่าน **Email / LINE** |

# 5. ปัจจัยความเสี่ยงและแนวทางรับมือ (Web-First Risks & Mitigation)

| ความเสี่ยง (Risk) | ผลกระทบ | แนวทางป้องกันและแก้ไข (Mitigation Plan) |
| :--- | :---: | :--- |
| แรงเสียดทานในการย้ายรูปจากมือถือเข้าคอม | สูง | ทำหน้า **Mobile Web Quick-Capture** ถ่ายเข้าคิว Cloud ทันที และรองรับ **Bulk Drag-and-Drop** บนคอม |
| ผู้ใช้หมดไฟในการบันทึก (User Drop-off) | สูง | ใช้ **Bulk Upload + Batch Scan AI** ตั้งแต่ Phase 1 และรองรับรหัสสั้นเขียนมือควบคู่ QR |
| ภาพห้องกว้างไม่ชัดจน AI สกัดของพลาด | สูง | บีบอัดภาพห้องที่ **1024–1280px** รักษาสัดส่วนภาพ และเพิ่ม **Review Checklist** ก่อนบันทึก |
| ข้อจำกัด LocalStorage และ Web Push บน iOS | กลาง | เก็บรูปบน Object Storage ใช้ IndexedDB แคชค้นหา และแจ้งเตือนผ่าน **Email / LINE** แทน Web Push |
| ค่า AI API สูงหรือผูกติดรุ่นโมเดลเก่า | กลาง | ใช้ AI Proxy แบบ Model-Agnostic สลับรุ่นผ่าน Config และควบคุมโควตาสแกนรายวัน |
| Dead Stock เตือนผิด / กดลบรายการพลาด | กลาง | กรองเฉพาะกลุ่ม "ใช้นานๆ ครั้ง / ตามฤดูกาล" พร้อม Confirmation และ **Undo Snackbar** ทุกการลบ |

# 6. แผนการทดสอบและการเปิดตัว (Web-First Release Strategy)

1. **Alpha Phase (ปลายสัปดาห์ที่ 5):** ทดสอบ Web App (Search-First), Relational DB, Bulk Photo Upload + AI Review Queue และระบบ Dual Labeling ใน 3–5 ครัวเรือน เพื่อวัดความเร็วในการนำรูปเข้าระบบและค้นหาจริง
2. **Closed Beta (ปลายสัปดาห์ที่ 10):** เปิดใช้งาน Real 3-Angle Room Analyzer (1024–1280px) พร้อม Review Checklist และ Mobile Web Quick-Capture / QR Scanner ในกลุ่ม 50 ครัวเรือน เพื่อปรับจูน Prompt และลดขั้นตอนการย้ายรูป
3. **Open Beta & Commercial Launch (สัปดาห์ที่ 16 เป็นต้นไป):** เปิดให้ใช้งานทั่วไปพร้อมระบบแจ้งเตือนผ่าน Email/LINE, Smart Dead Stock และ Pre-Shopping Web Check ก่อนทยอยปล่อยฟีเจอร์แชร์ในครอบครัวและผังห้อง 2D ในระยะถัดไป
