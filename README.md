# SmartEWasteApp

```
SmartEWasteApp/
├── frontend/   แอป Expo (React Native) — สแกนขยะด้วยกล้อง
├── backend/    Flask + YOLO — รับรูปและจำแนกขยะ
├── docker-compose.yml           รันทั้งคู่บนเครื่องพัฒนา
└── docker-compose.orangepi.yml  deploy บน Orange Pi
```

## รันด้วย Docker (ทั้ง frontend และ backend)

1. ติดตั้ง Docker Desktop และตรวจสอบว่า Docker ทำงานอยู่
2. รันจาก root ของโปรเจกต์

   ```bash
   docker compose up --build
   ```

3. เปิด Expo Web ที่ `http://localhost:8081` หรือใช้ Expo Go ตาม URL/QR ที่แสดง

คำสั่งที่ใช้บ่อย: `docker compose down`, `docker compose logs -f`

## รันแยกบนเครื่อง (ไม่ใช้ Docker)

### Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
python app.py
```

ตรวจสอบที่ `http://localhost:8000/health` ต้องได้ `"model_loaded": true`
โมเดลอยู่ที่ `backend/models/best.pt` (เปลี่ยนได้ด้วย env `MODEL_PATH`)

### Frontend

```bash
cd frontend
npm install
npx expo start
```

### ตั้งค่า URL สำหรับมือถือจริง

สร้างไฟล์ `frontend/.env.local` โดยใช้ IP ของคอมพิวเตอร์ในวง LAN เดียวกับมือถือ:

```env
EXPO_PUBLIC_API_URL=http://192.168.1.100:8000
```

Expo จะฝังค่า `EXPO_PUBLIC_*` ลงใน bundle ดังนั้นห้ามใส่ token หรือ secret ในตัวแปรชื่อนี้
