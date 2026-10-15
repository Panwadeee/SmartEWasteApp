# 1. Base Image: Expo SDK 57 ต้องการ Node.js 22.13.x ขึ้นไป
FROM node:22.13-alpine

# ติดตั้ง libc6-compat สำหรับ compatibility ของ library บางตัวบน Alpine
RUN apk add --no-cache libc6-compat

WORKDIR /app

# 2. ตั้งค่า Environment Variables
# - CI=1: ป้องกัน Expo CLI ค้างหน้ารอรับการกดคีย์บอร์ด (Non-interactive mode)
# - EXPO_NO_TELEMETRY=1: ปิดการส่งสถิติ telemetry
ENV CI=1 \
    EXPO_NO_TELEMETRY=1 \
    NODE_ENV=development

# 3. คัดลอกเฉพาะ package files เพื่อใช้ประโยชน์จาก Docker Layer Caching
COPY package*.json ./

# 4. ติดตั้ง Dependencies
RUN npm install

# 5. คัดลอกซอร์สโค้ดทั้งหมดเข้า
COPY . .

# 6. เปิดพอร์ต 8081 สำหรับ Expo Web / Metro Bundler
EXPOSE 8081

# 7. สั่งรัน Expo Web Mode
CMD ["npx", "expo", "start", "--web", "--port", "8081"]
