export type WasteType = 'ewaste' | 'recycle' | 'general' | 'danger';

export interface WasteGuide {
  type: WasteType;
  title: string;
  // จุดทิ้งที่แนะนำ
  text: string;
  // สารอันตรายหลักที่พบในขยะชิ้นนี้
  hazard?: string;
}

const DANGER_TITLE = 'ขยะอันตราย';
const EWASTE_TITLE = 'จุดทิ้ง E-Waste';
const EWASTE_TEXT = 'จุดรับทิ้งขยะอิเล็กทรอนิกส์ หรือกล่อง E-Waste Box ตามศูนย์ไอที';

// คีย์คือชื่อคลาสภาษาอังกฤษจากโมเดล (ตัวพิมพ์เล็ก)
const GUIDES: Record<string, WasteGuide> = {
  battery: {
    type: 'danger',
    title: DANGER_TITLE,
    text: 'ถังขยะอันตรายสีแดง ห้ามทิ้งรวมกับขยะทั่วไปเด็ดขาด',
    hazard: 'ปรอท (Hg)',
  },
  bulb: {
    type: 'danger',
    title: DANGER_TITLE,
    text: 'ถังขยะอันตรายสีแดง แนะนำห่อกระดาษป้องกันหลอดแตก',
    hazard: 'ไอปรอท (Hg)',
  },
  'cable charger': { type: 'ewaste', title: EWASTE_TITLE, text: EWASTE_TEXT, hazard: 'ตะกั่ว (Pb) ในฉนวนสายไฟ' },
  keyboard: { type: 'ewaste', title: EWASTE_TITLE, text: EWASTE_TEXT, hazard: 'ตะกั่ว (Pb) ในแผงวงจร' },
  mouse: { type: 'ewaste', title: EWASTE_TITLE, text: EWASTE_TEXT, hazard: 'ตะกั่ว (Pb) ในแผงวงจร' },
  phone: { type: 'ewaste', title: EWASTE_TITLE, text: EWASTE_TEXT, hazard: 'ลิเทียม (Li) ในแบตเตอรี่ เสี่ยงลุกไหม้' },
  'power strip': { type: 'ewaste', title: EWASTE_TITLE, text: EWASTE_TEXT, hazard: 'สารหน่วงไฟโบรมีน (BFRs)' },
  remote: { type: 'ewaste', title: EWASTE_TITLE, text: EWASTE_TEXT, hazard: 'ตะกั่ว (Pb) ในแผงวงจร' },
};

const FALLBACK: WasteGuide = { type: 'ewaste', title: EWASTE_TITLE, text: EWASTE_TEXT };

// class_name จาก backend อยู่ในรูป "ชื่อไทย (English)"
export function getWasteGuide(className: string): WasteGuide {
  const match = className.match(/\(([^()]*)\)\s*$/);
  const key = (match ? match[1] : className).trim().toLowerCase();
  return GUIDES[key] ?? FALLBACK;
}
