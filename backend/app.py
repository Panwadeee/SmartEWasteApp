import os
import io
import time
import torch
from flask import Flask, request, jsonify
from flask_cors import CORS
from ultralytics import YOLO
from PIL import Image, ImageOps

# ขนาดสูงสุดของรูปภาพที่รับได้ (10 MB) เพื่อป้องกัน DoS
MAX_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp', 'bmp'}

# ⚡ จำกัด Threads สำหรับ PyTorch บนบอร์ดขนาดเล็กเช่น Orange Pi เพื่อป้องกัน RAM/CPU Overload
torch.set_num_threads(2)

app = Flask(__name__)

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

# 2. ชื่อแสดงผลภาษาไทยของคลาสในโมเดล (จับคู่จากชื่อภาษาอังกฤษที่โมเดลส่งมา)
THAI_NAME_BY_EN = {
    "battery": "แบตเตอรี่/ถ่าน (battery)",
    "bulb": "หลอดไฟ (Bulb)",
    "cable charger": "สายชาร์จ (Cable Charger)",
    "keyboard": "คีย์บอร์ด (Keyboard)",
    "mouse": "เมาส์ (mouse)",
    "phone": "โทรศัพท์มือถือ (phone)",
    "power strip": "ปลั๊กพ่วง/รางปลั๊กไฟ (power strip)",
    "remote": "รีโมทคอนโทรล (remote)",
}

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