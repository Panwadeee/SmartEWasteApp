import os
import io
import time
import json
import base64
import torch
from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_sock import Sock
from ultralytics import YOLO
from PIL import Image, ImageOps

# ขนาดสูงสุดของรูปภาพที่รับได้ (10 MB) เพื่อป้องกัน DoS
MAX_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp', 'bmp'}

# ⚡ จำกัด Threads สำหรับ PyTorch บนบอร์ดขนาดเล็กเช่น Orange Pi เพื่อป้องกัน RAM/CPU Overload
torch.set_num_threads(2)

app = Flask(__name__)
sock = Sock(app)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 🌟 ปลดล็อก CORS สำหรับรองรับ Request จากทุกแพลตฟอร์ม
CORS(app, resources={
    r"/*": {
        "origins": "*",
        "methods": ["POST", "OPTIONS", "GET"],
        "allow_headers": ["Content-Type", "Authorization"]
    }
})

# 1. โหลดโมเดล YOLOv8 สำหรับ inference
MODEL_PATH = os.getenv("MODEL_PATH", "models/best.pt")
if not os.path.isabs(MODEL_PATH):
    MODEL_PATH = os.path.join(BASE_DIR, MODEL_PATH)
model = None

if os.path.exists(MODEL_PATH):
    try:
        model = YOLO(MODEL_PATH, task="detect")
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

# แปลงชื่อคลาสภาษาอังกฤษจากโมเดล -> "ชื่อไทย (English)" โดยจับคู่จากชื่อ ไม่ใช่ลำดับ
THAI_NAME_BY_EN = {
    name[name.rfind('(') + 1:-1].strip().lower(): name for name in CLASS_NAMES
}
THAI_NAME_BY_EN.update({
    "battery": "แบตเตอรี่/ถ่าน (battery)",
    "power strip": "ปลั๊กพ่วง/รางปลั๊กไฟ (power strip)",
})

def to_display_name(en_name: str) -> str:
    return THAI_NAME_BY_EN.get(en_name.strip().lower(), en_name)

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

                class_name = to_display_name(result.names.get(class_id, f"Unknown-{class_id}"))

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