import AsyncStorage from '@react-native-async-storage/async-storage';
import axios from 'axios';
import { CameraType, CameraView, useCameraPermissions } from 'expo-camera';
import { Stack, useRouter } from 'expo-router';
import * as Speech from 'expo-speech';
import { useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  LayoutChangeEvent,
  Platform,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';

const STORAGE_KEY = '@ewaste_history_logs';

interface DetectedBox {
  class_name: string;
  confidence: number;
  box: [number, number, number, number];
}

interface ScanResult {
  name: string;
  confidence: string;
}

interface DropOffLocation {
  text: string;
  type: 'ewaste' | 'recycle' | 'general' | 'danger';
  title: string;
}

interface HistoryItem {
  id: string;
  name: string;
  type: string;
  timestamp: string;
}

export default function ScanScreen() {
  const router = useRouter();
  const [permission, requestPermission] = useCameraPermissions();
  const [facing, setFacing] = useState<CameraType>('back');
  const [isProcessing, setIsProcessing] = useState<boolean>(false);
  const [scanCount, setScanCount] = useState<number>(0);

  const [scanResult, setScanResult] = useState<ScanResult | null>(null);
  const [dropOffLocation, setDropOffLocation] = useState<DropOffLocation | null>(null);

  const [detectedBoxes, setDetectedBoxes] = useState<DetectedBox[]>([]);
  const [imageSize, setImageSize] = useState<{ width: number; height: number }>({ width: 640, height: 480 });
  const [cameraLayout, setCameraLayout] = useState<{ width: number; height: number }>({ width: 0, height: 0 });

  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [scannedAt, setScannedAt] = useState<string | null>(null);

  const cameraRef = useRef<any>(null);
  const isProcessingRef = useRef<boolean>(false);
  const lastDetectedItemRef = useRef<string | null>(null);
  
  // ⏱️ ตัวแปรควบคุมเวลาหน่วง (Cooldown) ป้องกันการส่งซ้ำติดๆ กัน
  const cooldownTimerRef = useRef<number>(0);

  const getApiBaseUrl = () => {
    const configuredUrl = process.env.EXPO_PUBLIC_API_URL?.replace(/\/$/, '');
    if (configuredUrl) return configuredUrl;

    if (Platform.OS === 'web') {
      const host = typeof window !== 'undefined' && window.location.hostname ? window.location.hostname : 'localhost';
      return `http://${host}:8000`;
    }
    if (Platform.OS === 'android') return 'http://10.0.2.2:8000';
    return 'http://192.168.1.100:8000';
  };

  const getApiUrl = () => `${getApiBaseUrl()}/predict`;
  const getSaveApiUrl = () => `${getApiBaseUrl()}/save-trash`;

  // 🔄 ระบบ Auto-Detection Loop
  useEffect(() => {
    loadHistory();
    let isCancelled = false;

    const runLoop = async () => {
      while (!isCancelled) {
        // เช็คเงื่อนไข Cooldown (เว้นระยะ 4 วินาทีหลังตรวจพบ เพื่อความเสถียรและไม่ให้ยิง Line ถี่เกินไป)
        const now = Date.now();
        if (!isProcessingRef.current && cameraRef.current && now > cooldownTimerRef.current) {
          try {
            await handleAutoScan();
          } catch (e) {
            // ข้าม Error ย่อย
          }
        }
        await new Promise((resolve) => setTimeout(resolve, 1500)); // เช็คทุก 1.5 วินาที
      }
    };

    const startTimer = setTimeout(() => {
      runLoop();
    }, 1000);

    return () => {
      isCancelled = true;
      clearTimeout(startTimer);
    };
  }, []);

  const loadHistory = async () => {
    try {
      const storedData = await AsyncStorage.getItem(STORAGE_KEY);
      if (storedData) {
        setHistory(JSON.parse(storedData));
      }
    } catch (error) {
      console.log('Error loading history:', error);
    }
  };

  const saveHistoryToStorage = async (newHistory: HistoryItem[]) => {
    try {
      await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(newHistory));
    } catch (error) {
      console.log('Error saving history:', error);
    }
  };

  const triggerAutoSave = async (itemName: string, itemType: string, timeRecord: string, confidenceVal: string) => {
    const newEntry: HistoryItem = {
      id: Date.now().toString(),
      name: itemName,
      type: itemType,
      timestamp: timeRecord,
    };

    setHistory((prevHistory) => {
      const updatedHistory = [newEntry, ...prevHistory];
      saveHistoryToStorage(updatedHistory);
      return updatedHistory;
    });

    try {
      const formData = new URLSearchParams();
      formData.append('class_name', itemName);
      formData.append('type', itemType);
      formData.append('confidence', confidenceVal);

      await axios.post(getSaveApiUrl(), formData.toString(), {
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        timeout: 5000,
      });
      console.log('🚀 ส่งข้อมูลเข้า LINE Bot สำเร็จ!');
    } catch (error) {
      console.log('Error sending to LINE bot:', error);
    }
  };

  const handleClearHistory = async () => {
    try {
      await AsyncStorage.removeItem(STORAGE_KEY);
      setHistory([]);
    } catch (error) {
      console.log('Error clearing history:', error);
    }
  };

  const getDropOffGuide = (className: string): DropOffLocation => {
    const nameLower = className.toLowerCase();
    if (nameLower.match(/glass|แก้ว|metal|โลหะ|hdpe|pet|plastic|พลาสติกทั่วไป/i)) {
      return { title: 'ขยะรีไซเคิล', text: 'ถังขยะรีไซเคิลสีเหลือง สามารถรวบรวมเพื่อนำไปขายหรือส่งต่อได้', type: 'recycle' };
    }
    if (nameLower.match(/carpet|พรม|bags|กระเป๋า|case|เคสโน้ตบุ๊ก|ppe|อุปกรณ์ป้องกัน/i)) {
      return { title: 'ขยะทั่วไป', text: 'ถังขยะทั่วไปสีน้ำเงิน หรือจุดรวบรวมขยะชิ้นใหญ่ของชุมชน', type: 'general' };
    }
    if (nameLower.match(/battery|ถ่าน|power bank|พาวเวอร์แบงค์|vape|บุหรี่ไฟฟ้า|extinguisher|ถังดับเพลิง|cylinder|ถังแก๊ส/i)) {
      return { title: 'ขยะอันตราย', text: 'ถังขยะอันตรายสีแดง ห้ามทิ้งรวมกับขยะทั่วไปเด็ดขาด', type: 'danger' };
    }
    if (nameLower.match(/bulb|หลอดไฟ|lamp|โคมไฟ|lantern|ตะเกียง/i)) {
      return { title: 'ขยะอันตราย', text: 'ถังขยะอันตรายสีแดง แนะนำห่อกระดาษป้องกันหลอดแตก', type: 'danger' };
    }
    return { title: 'จุดทิ้ง E-Waste', text: 'จุดรับทิ้งขยะอิเล็กทรอนิกส์ หรือกล่อง E-Waste Box ตามศูนย์ไอที', type: 'ewaste' };
  };

  const speakResult = async (textToSpeak: string) => {
    try {
      const isSpeaking = await Speech.isSpeakingAsync();
      if (isSpeaking) await Speech.stop();
      Speech.speak(textToSpeak, { language: 'th-TH', pitch: 1.0, rate: 1.0 });
    } catch (error) {
      console.log('Speech Error:', error);
    }
  };

  const onCameraLayout = (event: LayoutChangeEvent) => {
    const { width, height } = event.nativeEvent.layout;
    setCameraLayout({ width, height });
  };

  const handleAutoScan = async () => {
    if (!cameraRef.current || isProcessingRef.current) return;
    isProcessingRef.current = true;
    setIsProcessing(true);

    try {
      const photo = await cameraRef.current.takePictureAsync({
        quality: 0.3,
        skipProcessing: true,
      });

      if (!photo || !photo.uri) {
        isProcessingRef.current = false;
        setIsProcessing(false);
        return;
      }

      let responseData: any = null;

      if (Platform.OS === 'web') {
        const responseBlob = await fetch(photo.uri);
        const blob = await responseBlob.blob();
        const formData = new FormData();
        formData.append('image', new File([blob], 'photo.jpg', { type: 'image/jpeg' }));

        const res = await axios.post(getApiUrl(), formData, { timeout: 4000 });
        responseData = res.data;
      } else {
        const formData = new FormData();
        formData.append('image', { uri: photo.uri, name: 'photo.jpg', type: 'image/jpeg' } as any);

        const res = await axios.post(getApiUrl(), formData, {
          headers: { 'Content-Type': 'multipart/form-data' },
          timeout: 4000,
        });
        responseData = res.data;
      }

      setScanCount((prev) => prev + 1);

      if (responseData && responseData.success) {
        const results: DetectedBox[] = responseData.results || [];
        setImageSize({
          width: responseData.image_width || 640,
          height: responseData.image_height || 480,
        });

        if (results.length > 0) {
          const topResult = results[0];
          setDetectedBoxes(results);
          setScanResult({ name: topResult.class_name, confidence: `${topResult.confidence}%` });

          const guide = getDropOffGuide(topResult.class_name);
          setDropOffLocation(guide);

          // 🛡️ ป้องกันการส่งซ้ำ: เช็คว่าเจอชิ้นเดิมซ้ำติดกันหรือไม่ หรืออยู่ในช่วง Cooldown
          if (lastDetectedItemRef.current !== topResult.class_name) {
            lastDetectedItemRef.current = topResult.class_name;

            // ตั้งเวลา Cooldown 4 วินาที ไม่ให้จับและส่ง LINE ซ้ำกับชิ้นเดิมทันที
            cooldownTimerRef.current = Date.now() + 4000;

            const now = new Date();
            const formattedDateTime = now.toLocaleString('th-TH', {
              day: '2-digit', month: 'short', year: 'numeric',
              hour: '2-digit', minute: '2-digit', second: '2-digit',
            });
            setScannedAt(formattedDateTime);

            speakResult(`ตรวจพบ ${topResult.class_name}`);
            triggerAutoSave(topResult.class_name, guide.title, formattedDateTime, topResult.confidence.toString());
          }
        } else {
          // หากเฟรมนี้ไม่เจอวัตถุ ให้เว้นระยะเล็กน้อยแล้วค่อยเคลียร์ เพื่อป้องกันกรอบกระพริบหลุดบ่อยเกินไป
          setDetectedBoxes([]);
          setScanResult(null);
          setDropOffLocation(null);
          lastDetectedItemRef.current = null;
        }
      }
    } catch (error) {
      // ข้าม Error ชั่วคราว
    } finally {
      isProcessingRef.current = false;
      setIsProcessing(false);
    }
  };

  if (!permission) {
    return (
      <View style={styles.centerContainer}>
        <ActivityIndicator size="large" color="#10b981" />
      </View>
    );
  }

  if (!permission.granted) {
    return (
      <View style={styles.centerContainer}>
        <View style={styles.permissionCard}>
          <Text style={styles.permissionIcon}>📷</Text>
          <Text style={styles.title}>ขอสิทธิ์เข้าถึงกล้อง</Text>
          <Text style={styles.subtitle}>เพื่อใช้ AI สแกนจำแนกขยะอิเล็กทรอนิกส์</Text>
          <TouchableOpacity style={[styles.primaryButton, { marginTop: 20 }]} onPress={requestPermission}>
            <Text style={styles.buttonText}>อนุญาตให้ใช้กล้อง</Text>
          </TouchableOpacity>
        </View>
      </View>
    );
  }

  const getBoxStyle = (type: string) => {
    switch (type) {
      case 'recycle': return { bg: '#fef9c3', border: '#facc15', text: '#713f12', icon: '♻️' };
      case 'general': return { bg: '#eff6ff', border: '#93c5fd', text: '#1e3a8a', icon: '🗑️' };
      case 'danger': return { bg: '#fee2e2', border: '#fca5a5', text: '#991b1b', icon: '🛑' };
      default: return { bg: '#f0fdf4', border: '#86efac', text: '#14532d', icon: '🔌' };
    }
  };

  const currentBoxStyle = dropOffLocation ? getBoxStyle(dropOffLocation.type) : null;

  return (
    <>
      <Stack.Screen options={{ headerShown: false }} />

      <ScrollView contentContainerStyle={styles.scrollContainer} showsVerticalScrollIndicator={false}>
        <StatusBar barStyle="light-content" backgroundColor="#0f172a" />

        <View style={styles.topBar}>
          <TouchableOpacity style={styles.backButton} onPress={() => router.back()} activeOpacity={0.7}>
            <Text style={styles.backButtonText}>⬅️ กลับหน้าหลัก</Text>
          </TouchableOpacity>
        </View>

        <View style={styles.header}>
          <View style={styles.statusBadgeRow}>
            <View style={styles.badgeContainer}>
              <View style={[styles.pulseDot, isProcessing && styles.pulseDotActive]} />
              <Text style={styles.badgeText}>Auto AI Detector Active</Text>
            </View>
          </View>
          <Text style={styles.title}>Smart E-Waste</Text>
          <Text style={styles.subtitle}>ระบบตรวจจับและแจ้งเตือนเข้า LINE อัตโนมัติ</Text>
        </View>

        {/* Camera Container */}
        <View style={styles.cameraContainer}>
          <View style={styles.cameraWrapper}>
            <CameraView style={styles.camera} facing={facing} ref={cameraRef} autofocus="on" />

            <View style={styles.scanOverlay} pointerEvents="none" onLayout={onCameraLayout}>
              <View style={[styles.corner, styles.topLeft]} />
              <View style={[styles.corner, styles.topRight]} />
              <View style={[styles.corner, styles.bottomLeft]} />
              <View style={[styles.corner, styles.bottomRight]} />

              {imageSize.width > 0 &&
                cameraLayout.width > 0 &&
                detectedBoxes.map((item, index) => {
                  const [x1, y1, x2, y2] = item.box;
                  const scaleX = cameraLayout.width / imageSize.width;
                  const scaleY = cameraLayout.height / imageSize.height;

                  return (
                    <View
                      key={index}
                      style={[
                        styles.boundingBox,
                        {
                          left: x1 * scaleX,
                          top: y1 * scaleY,
                          width: (x2 - x1) * scaleX,
                          height: (y2 - y1) * scaleY,
                        },
                      ]}
                    >
                      <View style={styles.tagBadge}>
                        <Text style={styles.tagText}>
                          {item.class_name} ({item.confidence}%) ✨
                        </Text>
                      </View>
                    </View>
                  );
                })}
            </View>
          </View>
        </View>

        {/* Result Card */}
        <View style={styles.resultCard}>
          <View style={styles.cardHeaderRow}>
            <Text style={styles.cardHeaderTitle}>📊 ผลการตรวจจับล่าสุด</Text>
            {scanResult && <View style={styles.activeDot} />}
          </View>

          <View style={styles.cardContent}>
            {scanResult ? (
              <View>
                <View style={styles.resultRow}>
                  <Text style={styles.resultLabel}>ชนิดของขยะ:</Text>
                  <Text style={styles.resultValue}>{scanResult.name}</Text>
                </View>
                <View style={styles.resultRow}>
                  <Text style={styles.resultLabel}>ความแม่นยำ:</Text>
                  <Text style={[styles.resultValue, { color: '#38bdf8' }]}>{scanResult.confidence}</Text>
                </View>

                {dropOffLocation && currentBoxStyle && (
                  <View
                    style={[
                      styles.dropOffContainer,
                      { backgroundColor: currentBoxStyle.bg, borderColor: currentBoxStyle.border },
                    ]}
                  >
                    <View style={styles.dropOffTitleRow}>
                      <Text style={styles.dropOffIcon}>{currentBoxStyle.icon}</Text>
                      <Text style={[styles.dropOffHeader, { color: currentBoxStyle.text }]}>
                        {dropOffLocation.title}
                      </Text>
                    </View>
                    <Text style={[styles.dropOffText, { color: currentBoxStyle.text }]}>
                      {dropOffLocation.text}
                    </Text>
                  </View>
                )}

                <View style={styles.autoSavedBadge}>
                  <Text style={styles.autoSavedBadgeText}>
                    ✅ บันทึกและส่งเข้า LINE สำเร็จ ({scannedAt || 'เมื่อสักครู่'})
                  </Text>
                </View>
              </View>
            ) : (
              <Text style={styles.placeholderText}>
                💡 นำขยะมาส่องหน้ากล้อง ระบบจะทำการตรวจจับ บันทึก และส่งเข้า LINE ให้อัตโนมัติทันที
              </Text>
            )}
          </View>
        </View>

        {/* History Log Card */}
        <View style={styles.historyCard}>
          <View style={styles.historyHeaderRow}>
            <Text style={styles.historyTitle}>📋 ประวัติการตรวจจับ ({history.length})</Text>
            {history.length > 0 && (
              <TouchableOpacity onPress={handleClearHistory} activeOpacity={0.7}>
                <Text style={styles.clearHistoryText}>ล้างประวัติ</Text>
              </TouchableOpacity>
            )}
          </View>

          {history.length === 0 ? (
            <Text style={styles.emptyHistoryText}>ยังไม่มีประวัติการบันทึก</Text>
          ) : (
            history.map((item) => (
              <View key={item.id} style={styles.historyItemRow}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.historyItemName}>{item.name}</Text>
                  <Text style={styles.historyItemType}>{item.type}</Text>
                </View>
                <Text style={styles.historyItemTime}>{item.timestamp}</Text>
              </View>
            ))
          )}
        </View>
      </ScrollView>
    </>
  );
}

const styles = StyleSheet.create({
  scrollContainer: {
    padding: 20,
    backgroundColor: '#0f172a',
    alignItems: 'center',
    minHeight: '100%',
    paddingBottom: 60,
  },
  centerContainer: {
    flex: 1,
    backgroundColor: '#0f172a',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 20,
  },
  permissionCard: {
    backgroundColor: '#1e293b',
    borderRadius: 20,
    padding: 30,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: '#334155',
    maxWidth: 400,
  },
  permissionIcon: { fontSize: 50, marginBottom: 15 },
  topBar: { width: '100%', maxWidth: 500, flexDirection: 'row', marginTop: 10, marginBottom: 5 },
  backButton: {
    backgroundColor: '#1e293b',
    paddingVertical: 8,
    paddingHorizontal: 16,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: '#334155',
  },
  backButtonText: { color: '#94a3b8', fontSize: 13, fontWeight: '600' },
  header: { alignItems: 'center', marginVertical: 15 },
  statusBadgeRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 8 },
  badgeContainer: {
    backgroundColor: 'rgba(56, 189, 248, 0.1)',
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: 'rgba(56, 189, 248, 0.3)',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  pulseDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: '#38bdf8',
  },
  pulseDotActive: {
    backgroundColor: '#34d399',
  },
  badgeText: { color: '#38bdf8', fontSize: 12, fontWeight: '700' },
  title: { fontSize: 26, fontWeight: '900', color: '#f8fafc', marginBottom: 4 },
  subtitle: { fontSize: 12, color: '#94a3b8', textAlign: 'center' },
  cameraContainer: {
    width: '100%',
    maxWidth: 500,
    height: 380,
    borderRadius: 24,
    overflow: 'hidden',
    borderWidth: 2,
    borderColor: '#334155',
    position: 'relative',
    elevation: 8,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 6 },
    shadowOpacity: 0.3,
    shadowRadius: 12,
  },
  cameraWrapper: { flex: 1, position: 'relative' },
  camera: { flex: 1 },
  scanOverlay: { position: 'absolute', top: 0, bottom: 0, left: 0, right: 0 },
  boundingBox: {
    position: 'absolute',
    borderWidth: 2,
    borderColor: '#34d399',
    borderRadius: 8,
    backgroundColor: 'rgba(52, 211, 153, 0.2)',
  },
  tagBadge: {
    position: 'absolute',
    top: -28,
    left: -2,
    backgroundColor: '#059669',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 6,
    borderBottomLeftRadius: 0,
  },
  tagText: { color: '#ffffff', fontSize: 11, fontWeight: '700' },
  corner: { position: 'absolute', width: 25, height: 25, borderColor: '#38bdf8' },
  topLeft: { top: '15%', left: '15%', borderTopWidth: 4, borderLeftWidth: 4, borderTopLeftRadius: 8 },
  topRight: { top: '15%', right: '15%', borderTopWidth: 4, borderRightWidth: 4, borderTopRightRadius: 8 },
  bottomLeft: { bottom: '15%', left: '15%', borderBottomWidth: 4, borderLeftWidth: 4, borderBottomLeftRadius: 8 },
  bottomRight: { bottom: '15%', right: '15%', borderBottomWidth: 4, borderRightWidth: 4, borderBottomRightRadius: 8 },
  primaryButton: {
    backgroundColor: '#10b981',
    paddingVertical: 14,
    paddingHorizontal: 24,
    borderRadius: 16,
    alignItems: 'center',
    justifyContent: 'center',
  },
  buttonText: { color: '#ffffff', fontSize: 14, fontWeight: '800' },
  resultCard: { width: '100%', maxWidth: 500, backgroundColor: '#1e293b', borderRadius: 20, padding: 20, marginTop: 16, borderWidth: 1, borderColor: '#334155' },
  cardHeaderRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 15 },
  cardHeaderTitle: { fontSize: 14, fontWeight: '700', color: '#f1f5f9' },
  activeDot: { width: 8, height: 8, borderRadius: 4, backgroundColor: '#34d399' },
  cardContent: { minHeight: 70, justifyContent: 'center' },
  resultRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 },
  resultLabel: { fontSize: 14, color: '#94a3b8', fontWeight: '500' },
  resultValue: { fontSize: 15, color: '#34d399', fontWeight: '800', maxWidth: '60%' },
  dropOffContainer: { marginTop: 12, padding: 14, borderRadius: 12, borderWidth: 1 },
  dropOffTitleRow: { flexDirection: 'row', alignItems: 'center', marginBottom: 6 },
  dropOffIcon: { fontSize: 16, marginRight: 6 },
  dropOffHeader: { fontSize: 13, fontWeight: '700' },
  dropOffText: { fontSize: 13, lineHeight: 20, fontWeight: '500' },
  autoSavedBadge: {
    backgroundColor: 'rgba(52, 211, 153, 0.1)',
    marginTop: 12,
    paddingVertical: 10,
    borderRadius: 10,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: 'rgba(52, 211, 153, 0.3)',
  },
  autoSavedBadgeText: { color: '#34d399', fontSize: 12, fontWeight: '700' },
  placeholderText: { color: '#94a3b8', fontSize: 13, textAlign: 'center', lineHeight: 20 },
  historyCard: {
    width: '100%',
    maxWidth: 500,
    backgroundColor: '#1e293b',
    borderRadius: 20,
    padding: 20,
    marginTop: 16,
    borderWidth: 1,
    borderColor: '#334155',
  },
  historyHeaderRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 },
  historyTitle: { fontSize: 14, fontWeight: '700', color: '#f1f5f9' },
  clearHistoryText: { color: '#f87171', fontSize: 12, fontWeight: '600' },
  emptyHistoryText: { color: '#94a3b8', fontSize: 13, textAlign: 'center', paddingVertical: 15 },
  historyItemRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: '#334155',
  },
  historyItemName: { color: '#34d399', fontSize: 14, fontWeight: '700' },
  historyItemType: { color: '#94a3b8', fontSize: 12, marginTop: 2 },
  historyItemTime: { color: '#cbd5e1', fontSize: 11, fontWeight: '500' },
});