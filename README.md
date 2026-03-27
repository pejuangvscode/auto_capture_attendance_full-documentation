# README - Sistem Presensi Wajah GKI Karawaci

Sistem presensi otomatis menggunakan face recognition berbasis YOLO + MobileNetV2 untuk gereja.

---

## Fitur Utama

- Face Detection: YOLO untuk deteksi wajah cepat & akurat
- Face Recognition: MobileNetV2 untuk pengenalan wajah dengan confidence score
- Auto Capture: Wajah tidak dikenal otomatis di-capture
- Multi-threading: Performa optimal 15-25 FPS
- Database Integration: Supabase PostgreSQL (opsional)
- CSV Export: Data kehadiran tersimpan lokal
- Modern UI: Interface clean dengan bounding box modern
- Attendance Cooldown: Cegah duplikasi absen dalam 1 jam

---

## Quick Start

### 1. Setup Environment

```bash
# Jalankan setup script
bash 00_setup_venv.sh

# Aktivasi virtual environment
source venv/bin/activate
```

### 2. Retrain Model

```bash
# Pertama kali: jalankan main system untuk capture wajah
python 01_main_system.py
# Tekan 'q' setelah wajah ter-capture

# Training model dengan wajah yang ter-capture
python 02_retrain_model.py
```

### 3. Jalankan Sistem

```bash
python 01_main_system.py
```

### 4. Rekam Video 720p

```bash
python 03_record_video.py
```

Opsional:

```bash
python 03_record_video.py --output data/videos/rekam.mp4 --duration 30
```

### 5. Ekstrak Wajah dari Video (Tanpa Database)

Video input diambil dari `data/videos` dan hanya 2 menit pertama yang diproses:

```bash
python 04_extract_faces_from_video.py
```

Opsional:

```bash
python 04_extract_faces_from_video.py --max-seconds 120 --output-dir data/unknown
```

### 6. Evaluasi Model (Accuracy/Precision/Recall/F1 + CI)

```bash
python 05_evaluate_model.py
```

Opsional:

```bash
python 05_evaluate_model.py --threshold 0.45 --bootstrap 2000 --limit-per-person 10
```

Split train/test agar lebih realistis (hindari evaluasi di data training):

```bash
python 05_evaluate_model.py --train-ratio 0.7 --seed 42
```

Tuning MobileNetV2 (lebih akurat, sedikit lebih lama):

- Tambah `MOBILENET_EPOCHS` di `config.py` (misal 12-20)
- Gunakan augmentasi (`MOBILENET_USE_AUGMENTATION = True`)
- Naikkan `MOBILENET_CONFIDENCE_THRESHOLD` jika terlalu banyak Unknown

**Kontrol:**
- `q` - Keluar
- `s` - Tampilkan statistik
- `+/-` - Kurangi/tambah frame skip

---

## Dokumentasi Lengkap

Untuk instalasi di Raspberry Pi, lihat:
- INSTALASI_RASPBERRY_PI.md - Panduan lengkap step-by-step

Dokumentasi lainnya:
- PANDUAN_LENGKAP.md - Panduan lengkap sistem
- SUPABASE_SETUP.md - Setup database Supabase
- DOKUMENTASI_ALGORITMA_FLOW.md - Arsitektur, algoritma, flow, dan cara penggunaan end-to-end

---

## Dependencies

### Core Libraries
- **Python**: 3.8+
- **OpenCV**: 4.8.1.78 (opencv-contrib-python)
- **PyTorch**: 2.1.0
- **TorchVision**: 0.16.0 (MobileNetV2)
- **Ultralytics**: 8.0.220 (YOLO)
- **InsightFace**: 0.7.3 (legacy ArcFace module)
- **ONNX Runtime**: 1.16.0
- **PostgreSQL**: psycopg2-binary 2.9.9

### Full List
Lihat `requirements.txt` untuk daftar lengkap.

---

## Struktur Project

```
pkm/
├── 00_setup_venv.sh           # Setup script
├── 01_main_system.py          # Main program
├── 02_retrain_model.py        # Training script (MobileNetV2)
├── 03_record_video.py         # Rekam video 720p
├── 04_extract_faces_from_video.py # Ekstrak wajah dari video
├── config.py                  # Konfigurasi
├── face_detector_yolo.py      # YOLO detector
├── face_encoder_arcface.py    # Legacy ArcFace encoder
├── face_recognizer_arcface.py # Legacy ArcFace recognizer
├── face_recognizer_mobilenet.py # MobileNetV2 recognizer
├── attendance_manager.py      # Attendance handler
├── unknown_face_collector.py  # Auto capture handler
├── supabase_manager.py        # Database handler
├── requirements.txt           # Python dependencies
├── .env.example               # Template environment config
├── README.md                  # Dokumentasi ini
├── INSTALASI_RASPBERRY_PI.md  # Panduan Raspberry Pi
├── PANDUAN_LENGKAP.md         # Panduan lengkap
├── SUPABASE_SETUP.md          # Setup database
└── data/                      # Data folder
    ├── faces/                 # Training images
    ├── unknown/               # Captured unknown faces
    ├── mobilenetv2_face.pth   # Trained model
    └── attendance.csv         # Attendance records
```

---

## Konfigurasi

### Setup Supabase (Opsional)

1. Copy `.env.example` ke `.env`:
```bash
cp .env.example .env
```

2. Edit `.env` dengan kredensial Supabase:
```env
DATABASE_URL=postgresql://postgres.[PROJECT_ID]:[PASSWORD]@[HOST]:6543/postgres
DB_PASSWORD=your-password
JENIS_KEBAKTIAN=Minggu Pagi
SESI_IBADAH=1
```

3. Migrate database schema (di project Prisma):
```bash
npx prisma db push
```

### Konfigurasi Kamera & Deteksi

Edit `config.py`:

```python
# Kamera
CAMERA_INDEX = 0  # Ubah jika ada multiple camera
FRAME_WIDTH = 1280
FRAME_HEIGHT = 720

# Threshold
FACE_DETECTION_THRESHOLD = 0.5  # YOLO (0-1)
MOBILENET_CONFIDENCE_THRESHOLD = 0.70  # MobileNetV2 (0-1)

# Capture
FRAMES_TO_CAPTURE = 5  # Jumlah foto per wajah
ATTENDANCE_COOLDOWN = 3600  # Cooldown 1 jam

```

---

## Troubleshooting

### Import Error: ultralytics

```bash
source venv/bin/activate
pip install ultralytics
```

### OpenCV GUI Error

```bash
pip uninstall -y opencv-python opencv-python-headless
pip install opencv-contrib-python
```

### Kamera Tidak Terdeteksi

```bash
# Cek device
ls /dev/video*

# Test kamera
python -c "import cv2; cap = cv2.VideoCapture(0); print('OK' if cap.read()[0] else 'FAIL')"
```

Ubah `CAMERA_INDEX` di `config.py` jika perlu.

### FPS Rendah di Raspberry Pi

1. Kurangi resolusi:
```python
# config.py
FRAME_WIDTH = 640
FRAME_HEIGHT = 480
```

2. Tambah frame skip (tekan `-` saat running)

3. Resize frame di `01_main_system.py`:
```python
frame = cv2.resize(frame, (640, 480))
```

---

## Workflow

### 1. First Time Setup
```
Setup venv → Capture wajah → Retrain model → Run system
```

### 2. Tambah Wajah Baru
```
Run system → Wajah ter-capture → Retrain model
```

### 3. Daily Operation
```
Jalankan 01_main_system.py → Monitor kehadiran
```

---

## Algoritma

### Face Detection (YOLO)
- Model: `yolov8n-face` (lightweight, cepat)
- Threshold: 0.5 (configurable)
- Output: Bounding box coordinates

### Face Recognition (MobileNetV2)
- Model: `mobilenet_v2` (TorchVision)
- Output: Softmax classification
- Threshold: 0.70 (configurable)

### Image Preprocessing
- Auto padding: 15% border
- Auto resize: 640px for encoding
- Color space: BGR (OpenCV native)

---

## Performance

### Raspberry Pi 4 (4GB)
- **FPS**: 15-25 FPS (multi-threading)
- **Detection**: Real-time
- **Recognition**: < 100ms per face
- **Attendance Save**: Async (no UI freeze)

### Optimasi
- **Frame skip**: Skip 2 frame default (configurable)
- **Multi-threading**: 3 threads (capture, process, attendance)
- **Queue system**: Non-blocking async operations

---

## Keamanan

- Environment variables di `.env` (not committed)
- Database connection pooling
- SQL injection protection (parameterized queries)
- Password hashing (jika diperlukan di masa depan)

---

## License

(c) 2025 GKI Karawaci - Internal Use Only

---

## Credits

**Libraries:**
- [Ultralytics YOLO](https://github.com/ultralytics/ultralytics)
- [TorchVision](https://pytorch.org/vision/stable/models/generated/torchvision.models.mobilenet_v2.html)
- [InsightFace](https://github.com/deepinsight/insightface) (legacy modules)
- [OpenCV](https://opencv.org/)
- [PyTorch](https://pytorch.org/)

**Database:**
- [Supabase](https://supabase.com/)

---

## Support

Untuk masalah atau pertanyaan, hubungi tim IT GKI Karawaci.

---

Happy coding & God bless!