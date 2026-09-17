import os
import io
import time
import json
import base64
import torch
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from flask_sock import Sock
from ultralytics import YOLO
from PIL import Image, ImageOps
import requests

# ขนาดสูงสุดของรูปภาพที่รับได้ (10 MB) เพื่อป้องกัน DoS
MAX_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp', 'bmp'}

# ⚡ จำกัด Threads สำหรับ PyTorch บนบอร์ดขนาดเล็กเช่น Orange Pi เพื่อป้องกัน RAM/CPU Overload
torch.set_num_threads(2)

app = Flask(__name__)
sock = Sock(app)

UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# 🌟 ปลดล็อก CORS สำหรับรองรับ Request จากทุกแพลตฟอร์ม
CORS(app, resources={
    r"/*": {
        "origins": "*",
        "methods": ["POST", "OPTIONS", "GET"],
        "allow_headers": ["Content-Type", "Authorization"]
    }
})

# =========================================================================
# 🔑 LINE Bot Config (ใส่ Token และ User ID ครบถ้วนแล้
# =========================================================================
LINE_CHANNEL_ACCESS_TOKEN = os.getenv(
    'LINE_CHANNEL_ACCESS_TOKEN', 
    'X2TYMO5sn0XZ2o1lXTQsLGzW5tipKKWYkNCXnGOR1WdOcaJP398ct4tnGretBS99jsBAVO87WhqER3mupvMO1U6MasY49UZT7xRGBdZpFi9cVsv1mIUF5/1SzTVyjODAnd/qwfRbG8r5tC3pFgmI1gdB04t89/1O/w1cDnyilFU='
)
LINE_USER_ID = os.getenv(
    'LINE_USER_ID', 
    'Uc253e73f562f09f2d838c939eccbfdd3'
)

if not LINE_CHANNEL_ACCESS_TOKEN or LINE_CHANNEL_ACCESS_TOKEN == 'ใส่_Channel_Access_Token_ของคุณตรงนี้':
    print("❌ CRITICAL WARNING: LINE_CHANNEL_ACCESS_TOKEN ยังไม่ได้ถูกกำหนดค่า!")
else:
    print(f"🔑 LINE Token พร้อมใช้งาน (ความยาว: {len(LINE_CHANNEL_ACCESS_TOKEN)} ตัวอักษร)")

if not LINE_USER_ID or LINE_USER_ID == 'ใส่_User_ID_หรือ_Group_ID_ของคุณตรงนี้':
    print("❌ CRITICAL WARNING: LINE_USER_ID ยังไม่ได้ถูกกำหนดค่า!")
else:
    print(f"👤 LINE User ID พร้อมใช้งาน: {LINE_USER_ID}")

# 1. โหลดโมเดล YOLOv8
MODEL_PATH = "models/best.pt"
model = None

if os.path.exists(MODEL_PATH):
    try:
        model = YOLO(MODEL_PATH)
        print(f"🤖 โหลดโมเดล AI สำเร็จจาก: {MODEL_PATH}")
        dummy_img = Image.new('RGB', (640, 640), color=(128, 128, 128))
        with torch.inference_mode():
            model(dummy_img, imgsz=640, conf=0.25, verbose=False)
        print("⚡ Warm-up AI สำเร็จ พร้อมรับคำขอแบบ Real-time (conf=0.25, imgsz=640)")
    except Exception as e:
        print(f"⚠️ เกิดข้อผิดพลาดในการโหลดโมเดล: {e}")
else:
    print(f"❌ ไม่พบไฟล์โมเดลในพาธ {MODEL_PATH}")

# 2. รายชื่อคลาสขยะอิเล็กทรอนิกส์ (119 คลาส)
CLASS_NAMES = [
    "เครื่องปรับอากาศ (Air Conditioner)", "ปั๊มลม (Air Pump)", "เครื่องขยายเสียง (Amplifier)",
    "จอวิทยุรถยนต์แอนดรอยด์ (Android Car Radio)", "เสาอากาศ (Antenae)", "เครื่องใช้ไฟฟ้าทั่วไป (Appliances)",
    "กระเป๋า (Bags)", "เครื่องชาร์จแบตเตอรี่ (Battery Charger)", "เครื่องปั่น (Blender)",
    "หลอดไฟ (Bulb)", "สายชาร์จ (Cable Charger)", "เครื่องคิดเลข (Calculator)",
    "กล้องถ่ายรูป (Camera)", "ตัวเก็บประจุ (Capacitator)", "เครื่องอ่านการ์ด (Card Reader)",
    "พรม (Carpet)", "ถ่านกระดุม (Cell Battery)", "เบรกเกอร์วงจร (Circuit Breaker)",
    "เครื่องชงกาแฟ (Coffee Maker)", "หม้อหุงต้ม (Cooking Pot)", "เครื่องเล่น DVD (DVD Player)",
    "กล่องถอดรหัส/กล่องรับสัญญาณ (Decorder)", "หม้อทอดไร้น้ำมัน (Deep Fryer)", "ไดรฟ์เขียน DVD คอมพิวเตอร์ (Desktop DVD Writer)",
    "เครื่องล้างจาน (Dish washer)", "เครื่องเล่นแผ่นดิสก์ (Disk Player)", "แท่นวางด็อกกิ้ง (Docking Station)",
    "สายพ่วง/ปลั๊กสามตา (Extension)", "ฮาร์ดดิสก์พกพา (External Hard Drive)", "ถังดับเพลิง (Extinguisher)",
    "พัดลม (Fan)", "เครื่องแฟกซ์ (Fax Machine)", "ไม้ตียุง (Fly Swatter)",
    "ตู้เย็น (Fridge)", "เครื่องเล่นเกม (Gamer)", "ถังแก๊ส (Gas Cylinder)",
    "แก้ว (Glass)", "พลาสติก HDPE (HDPE)", "เครื่องผสมอาหารแบบมือถือ (Hand Mixer)",
    "หูฟังครอบหู (Headphone)", "เครื่องทำความร้อน (Heater)", "เครื่องเป่าลมร้อน (Hot Air gun)",
    "ไอพอด/เครื่องเล่นเพลง (I Pods)", "โทรศัพท์ระบบ IP (IP Phone)", "สายอินเทอร์เน็ต (Internet Cables)",
    "กาต้มน้ำไฟฟ้า (Kettle)", "คีย์บอร์ด (Keyboard)", "โคมไฟ (Lamps)",
    "ตะเกียง (Lantern)", "โน้ตบุ๊ก (Laptop)", "แบตเตอรี่โน้ตบุ๊ก (Laptop battery)",
    "กระเป๋า/เคสโน้ตบุ๊ก (Laptop case)", "โลหะ (Metals)", "ไมโครโฟน (Microphone)",
    "ไมโครเวฟ (Microwave)", "แผงวงจรหลัก/เมนบอร์ด (Motherboard)", "มอเตอร์ (Motor)",
    "เครื่องพ่นยา (Nebulizer Compressor)", "ตู้สาขาโทรศัพท์ (PBX)", "พลาสติก PET (PET)",
    "จอยเกม PS (PS Pad Controls)", "ที่เจาะกระดาษ (Paperpunch)", "แผงกระจายสายแลน (Patch panel)",
    "เครื่องถ่ายเอกสาร (Photo Copier)", "คีย์บอร์ดไฟฟ้า/เปียโน (Piano)", "กลองชุดดิจิทัลพกพา (Portable DIgital Drumset)",
    "สายไฟเครื่องใช้ไฟฟ้า (Power Cord)", "พาวเวอร์ซัพพลาย (Power Supply Unit)", "เครื่องพิมพ์ (Printer)",
    "แรมคอมพิวเตอร์ (RAM)", "หัวสายแลน RJ 45 (RJ 45)", "เราเตอร์ (Router)",
    "จานดาวเทียม (Satelite Dish)", "เครื่องสแกนเนอร์ (Scanner)", "เครื่องทำลายเอกสาร (Shredder)",
    "สมาร์ทวอทช์ (Smart Watch)", "หัวแร้งบัดกรี (Solder Gun)", "ปากกาสไตลัส (Stylus Pens)",
    "ตลับหมึกโทนเนอร์ (Tonner Catridge)", "สายสัญญาณวิดีโอ/VGA/HDMI (Video Cables)", "อะแดปเตอร์แปลงไฟ (adapter)",
    "สายไฟทั่วไป (cables)", "เครื่องเล่นเทปคาสเซ็ท (cassette deck)", "คอมพิวเตอร์ (computer)",
    "ถ่านไฟฉาย/ถ่านแห้ง (dry cell batteries)", "หูฟังขนาดเล็ก/In-ear (earphones)", "เตารีด (iron box)",
    "อะแดปเตอร์โน้ตบุ๊ก (laptopadapter)", "จอภาพ/มอนิเตอร์ (monitor)", "ขาตั้งจอภาพ (monitor stand)",
    "เมาส์ (mouse)", "โทรศัพท์มือถือ (phone)", "พลาสติกทั่วไป (plastic)",
    "ระบบไฟสำรอง (power backup)", "พาวเวอร์แบงค์ (power bank)", "อุปกรณ์ป้องกันส่วนบุคคล (ppe)",
    "อุปกรณ์เสริมเครื่องพิมพ์ (printer accessories)", "ฐานเครื่องพิมพ์ (printer base)", "วิทยุ (radio)",
    "รีโมทคอนโทรล (remote)", "ลูกกลิ้ง/แกนหมุน (rollers)", "เครื่องทำแซนด์วิช (sandwich maker)",
    "เครื่องเซิร์ฟเวอร์ (server)", "ชุดยึดตู้เซิร์ฟเวอร์ (server mounting kits)", "เต้ารับ/ปลั๊กไฟ (socket)",
    "ลำโพง (speaker)", "สวิตช์เครือข่าย (switch)", "เคสคอมพิวเตอร์/ตัวเครื่อง (system unit)",
    "แท็บเล็ต (tablet)", "โทรทัศน์ (television)", "เครื่องปิ้งขนมปัง (toaster)",
    "ผงหมึกพิมพ์ (toner)", "เครื่องเล่นแผ่นเสียง (turn table)", "เครื่องพิมพ์ดีด (typewritter)",
    "เครื่องสำรองไฟ UPS (ups)", "เครื่องดูดฝุ่น (vacuum cleaner)", "บุหรี่ไฟฟ้า (vape)",
    "วิทยุสื่อสาร VHF (vhf radio)", "ตู้กดน้ำดื่ม (water dispenser)"
]

def allowed_file(filename: str) -> bool:
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def process_inference(image_bytes, imgsz=640, conf=0.15, iou=0.45):
    if model is None:
        raise ValueError("โมเดล AI ยังไม่ได้ถูกโหลด")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError(f"ไฟล์รูปใหญ่เกิน {MAX_IMAGE_BYTES // 1024 // 1024} MB")

    raw_image = Image.open(io.BytesIO(image_bytes))
    image = ImageOps.exif_transpose(raw_image).convert("RGB")
    img_w, img_h = image.size

    with torch.inference_mode():
        results = model(image, conf=conf, iou=iou, imgsz=imgsz, verbose=False)

    predictions = []
    for result in results:
        if result.boxes is not None:
            for box in result.boxes:
                class_id = int(box.cls[0])
                confidence = float(box.conf[0])
                x1, y1, x2, y2 = box.xyxy[0].tolist()

                if class_id < len(CLASS_NAMES):
                    class_name = CLASS_NAMES[class_id]
                else:
                    class_name = result.names.get(class_id, f"Unknown-{class_id}")

                predictions.append({
                    "class_id": class_id,
                    "class_name": class_name,
                    "confidence": round(confidence * 100, 2),
                    "box": [round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)]
                })

    raw_image.close()
    image.close()
    
    predictions = sorted(predictions, key=lambda x: x['confidence'], reverse=True)
    return predictions, img_w, img_h

# =========================================================================
# 🔌 WEBSOCKET ENDPOINT
# =========================================================================
@sock.route('/ws/predict')
def ws_predict(ws):
    print("🔌 WebSocket Client Connected!")
    while True:
        try:
            data = ws.receive()
            if data is None:
                break

            if isinstance(data, (bytes, bytearray)):
                image_bytes = bytes(data)
            elif isinstance(data, str):
                if data.startswith('data:image'):
                    base64_data = data.split(',', 1)[1]
                    image_bytes = base64.b64decode(base64_data)
                else:
                    image_bytes = base64.b64decode(data)
            else:
                ws.send(json.dumps({"success": False, "error": "Unsupported data type"}))
                continue

            if len(image_bytes) > MAX_IMAGE_BYTES:
                ws.send(json.dumps({"success": False, "error": "Image too large"}))
                continue

            start_t = time.time()
            predictions, img_w, img_h = process_inference(image_bytes, imgsz=640, conf=0.15)
            latency_ms = round((time.time() - start_t) * 1000, 1)

            response = {
                "success": True,
                "results": predictions,
                "image_width": img_w,
                "image_height": img_h,
                "latency_ms": latency_ms,
                "timestamp": time.time()
            }
            ws.send(json.dumps(response))

        except Exception as e:
            print("⚠️ WS Frame Error:", e)
            try:
                ws.send(json.dumps({"success": False, "error": str(e)}))
            except Exception:
                break
    print("🔌 WebSocket Client Disconnected")

# =========================================================================
# 🌐 HTTP ENDPOINTS
# =========================================================================
@app.route('/predict', methods=['POST'])
def predict():
    if model is None:
        return jsonify({"error": "เซิร์ฟเวอร์ยังไม่ได้โหลดโมเดล AI"}), 500

    if 'image' not in request.files:
        return jsonify({"error": "ไม่พบไฟล์รูปภาพที่ส่งมา"}), 400

    file = request.files['image']
    if file.filename and not allowed_file(file.filename):
        return jsonify({"error": "ประเภทไฟล์ไม่ได้รับอนุญาต"}), 400

    try:
        start_t = time.time()
        image_bytes = file.read()
        predictions, img_w, img_h = process_inference(image_bytes, imgsz=640, conf=0.15)
        latency_ms = round((time.time() - start_t) * 1000, 1)

        return jsonify({
            "success": True,
            "message": "วิเคราะห์ภาพเสร็จสิ้น",
            "image_width": img_w,
            "image_height": img_h,
            "latency_ms": latency_ms,
            "results": predictions
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"เกิดข้อผิดพลาด: {str(e)}"}), 500

@app.route('/uploads/<path:filename>', methods=['GET'])
def uploaded_file(filename):
    safe_name = os.path.basename(filename)
    return send_from_directory(UPLOAD_FOLDER, safe_name)

@app.route('/save-trash', methods=['POST'])
def save_trash():
    try:
        class_name = request.form.get('class_name', 'ไม่ระบุ')
        trash_type = request.form.get('type', 'ไม่ระบุ')
        confidence = request.form.get('confidence', '0')
        image_url = None

        print(f"📥 ได้รับคำขอบันทึกขยะ: {class_name} [{trash_type}] ความมั่นใจ: {confidence}%")

        if 'image' in request.files:
            file = request.files['image']
            if file.filename and file.filename != '':
                if allowed_file(file.filename):
                    filename = f"trash_{int(time.time())}.jpg"
                    file_path = os.path.join(UPLOAD_FOLDER, filename)
                    file.save(file_path)
                    host_ip = request.host
                    image_url = f"http://{host_ip}/uploads/{filename}"

        # 🔍 ตรวจสอบความพร้อมของ Token และ User ID
        if not LINE_CHANNEL_ACCESS_TOKEN or LINE_CHANNEL_ACCESS_TOKEN == 'ใส่_Channel_Access_Token_ของคุณตรงนี้':
            print("⚠️ LINE Token ไม่ถูกต้องหรือยังไม่ได้ใส่")
            return jsonify({"success": False, "error": "LINE Token is missing or invalid."}), 400

        if not LINE_USER_ID or LINE_USER_ID == 'ใส่_User_ID_หรือ_Group_ID_ของคุณตรงนี้':
            print("⚠️ LINE User ID ไม่ถูกต้องหรือยังไม่ได้ใส่")
            return jsonify({"success": False, "error": "LINE User ID is missing or invalid."}), 400

        message_text = (
            f"📌 บันทึกการทิ้งขยะใหม่:\n"
            f"- ชนิดขยะ: {class_name}\n"
            f"- ประเภท: {trash_type}\n"
            f"- ความแม่นยำ: {confidence}%"
        )

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {LINE_CHANNEL_ACCESS_TOKEN}"
        }

        messages = [{"type": "text", "text": message_text}]
        
        if image_url:
            messages.append({
                "type": "image",
                "originalContentUrl": image_url,
                "previewImageUrl": image_url
            })

        payload = {"to": LINE_USER_ID, "messages": messages}
        
        print("🚀 กำลังส่งข้อมูลไปยัง LINE Messaging API...")
        response = requests.post("https://api.line.me/v2/bot/message/push", headers=headers, json=payload, timeout=10)

        print(f"📡 LINE API Response Code: {response.status_code}")
        print(f"📡 LINE API Response Body: {response.text}")

        if response.status_code != 200:
            if "image" in response.text.lower() or response.status_code == 400:
                print("⚠️ ลองส่งเฉพาะข้อความ (Text-only) เนื่องจาก LINE ปฏิเสธ URL รูปภาพภายในวงแลน")
                payload_text_only = {"to": LINE_USER_ID, "messages": [{"type": "text", "text": message_text}]}
                response_retry = requests.post("https://api.line.me/v2/bot/message/push", headers=headers, json=payload_text_only, timeout=10)
                if response_retry.status_code == 200:
                    return jsonify({"success": True, "message": "ส่งข้อความเข้า LINE สำเร็จ (ข้ามรูปภาพเนื่องจากติดข้อจำกัด HTTP ของ LINE)"}), 200

            return jsonify({"success": False, "error": f"LINE API Error: {response.text}"}), 500

        return jsonify({"success": True, "message": "บันทึกและส่งเข้า LINE สำเร็จ"}), 200

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        "status": "online",
        "model_loaded": model is not None,
        "model_path": MODEL_PATH,
        "device": "cpu"
    })

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8000, debug=False)