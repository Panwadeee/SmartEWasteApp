# 1. Base Image: Python 3.10-slim
FROM python:3.10-slim

# 2. ตั้งค่า Environment Variables เพื่อความเร็วและประหยัด RAM บนบอร์ด Orange Pi (ARM / 1GB RAM)
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    YOLO_CONFIG_DIR=/tmp \
    OMP_NUM_THREADS=2 \
    MKL_NUM_THREADS=2 \
    OPENBLAS_NUM_THREADS=2

# 3. กำหนด Working Directory
WORKDIR /app

# 4. ติดตั้ง System Dependencies ที่จำเป็นสำหรับ OpenCV / PyTorch บน Linux/ARM
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# 5. ติดตั้ง PyTorch CPU-only (ขนาดเล็กเพียง ~140MB แทน 2.8GB CUDA โดยใช้ --extra-index-url)
RUN pip install --no-cache-dir torch torchvision --extra-index-url https://download.pytorch.org/whl/cpu

# 6. คัดลอกและติดตั้ง Python Dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 7. คัดลอกโค้ดและโมเดลทั้งหมดเข้ามา
COPY . .

# 8. สร้างโฟลเดอร์ uploads
RUN mkdir -p uploads

# 9. เปิดพอร์ต 8000 (HTTP & WebSocket)
EXPOSE 8000

# 10. รัน Gunicorn ด้วย 1 Worker + 4 Threads
CMD ["gunicorn", "--worker-class", "gthread", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "4", "--timeout", "120", "app:app"]
