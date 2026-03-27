# Dokumentasi Algoritma, Flow, dan Cara Penggunaan

Dokumen ini menjelaskan arsitektur sistem presensi wajah GKI Karawaci yang saat ini menggunakan **YOLO + MobileNetV2**.

---

## 1) Gambaran Arsitektur

Komponen utama:

1. `01_main_system.py`
   - Runtime presensi real-time dari kamera.
   - Menjalankan 3 thread: capture frame, process face, attendance worker.
2. `face_detector_yolo.py`
   - Deteksi wajah (bounding box) dengan model YOLO face.
3. `face_recognizer_mobilenet.py`
   - Klasifikasi identitas wajah dengan model `MobileNetV2` (`.pth`).
4. `unknown_face_collector.py`
   - Menyimpan wajah `Unknown` untuk diproses pada retraining.
5. `attendance_manager.py`
   - Mencatat kehadiran (CSV, opsional database).
6. `02_retrain_model.py`
   - Memproses data wajah baru, retrain model MobileNetV2, simpan `data/mobilenetv2_face.pth`.
7. `05_evaluate_model.py`
   - Evaluasi metrik model: Accuracy, Precision, Recall, F1, FAR, FRR + 95% CI.

---

## 2) Algoritma Inti

### A. Deteksi Wajah (YOLO)

Input: frame kamera (BGR)

Langkah:
1. Model YOLO membaca frame.
2. Mengembalikan list bounding box wajah dalam format `(top, right, bottom, left)`.
3. Hanya wajah dengan confidence di atas `FACE_DETECTION_THRESHOLD` yang dipakai.

Output: daftar wajah terdeteksi per frame.

### B. Pengenalan Wajah (MobileNetV2)

Input: crop wajah hasil deteksi

Preprocessing:
1. Expand bounding box (margin) agar area wajah lebih stabil.
2. Resize ke `MOBILENET_IMG_SIZE` (default 224).
3. Normalisasi ImageNet mean/std.

Inferensi:
1. Forward pass ke MobileNetV2.
2. Softmax untuk probabilitas per kelas (nama jemaat).
3. Ambil probabilitas tertinggi sebagai prediksi.
4. Jika probabilitas < `MOBILENET_CONFIDENCE_THRESHOLD` -> label `Unknown`.

Output: `(name, confidence)`.

### C. Pencatatan Kehadiran

1. Hanya prediksi selain `Unknown` yang dikirim ke attendance queue.
2. Worker async memproses queue agar UI tidak freeze.
3. Cooldown dipakai untuk mencegah duplikasi absen dalam waktu dekat.

### D. Auto-Capture Unknown

1. Wajah `Unknown` di-track antar frame (berdasarkan posisi).
2. Setiap orang unknown dikumpulkan beberapa frame (`FRAMES_TO_CAPTURE`).
3. Data disimpan ke `data/unknown/<session_or_name>/`.
4. Saat retraining, data unknown dipindahkan ke `data/faces/<nama>/`.

---

## 3) Flow Sistem

### Flow Real-Time

1. Kamera membaca frame.
2. Thread proses melakukan deteksi wajah (YOLO).
3. Untuk tiap wajah:
   - Jika recognized -> kirim ke worker kehadiran.
   - Jika unknown -> kirim ke unknown collector.
4. UI menggambar bounding box + label.
5. Tombol kontrol:
   - `q`: keluar
   - `s`: statistik hari ini
   - `f`: fullscreen on/off
   - `+/-`: ubah frame skip

### Flow Retraining

1. Jalankan `02_retrain_model.py`.
2. Unknown folder dipindah/di-rename menjadi dataset berlabel.
3. Dataset di-load dari `data/faces/` menggunakan `ImageFolder`.
4. Split train/val berdasarkan `MOBILENET_TRAIN_RATIO`.
5. Training MobileNetV2:
   - augmentation (opsional)
   - class-weighted loss
   - label smoothing
   - LR scheduler
   - freeze/unfreeze feature extractor
6. Simpan model ke `data/mobilenetv2_face.pth`.

### Flow Evaluasi

1. Jalankan `05_evaluate_model.py`.
2. Mode default: pakai model `.pth` tersimpan.
3. Mode split (`--train-ratio`): train-test split untuk evaluasi lebih realistis.
4. Hitung metrik + bootstrap CI 95%.

---

## 4) Cara Penggunaan (End-to-End)

### 4.1 Setup Environment

```bash
bash 00_setup_venv.sh
source venv/bin/activate
```

### 4.2 Jalankan Presensi Real-Time

```bash
python 01_main_system.py
```

### 4.3 Retrain Model Setelah Ada Wajah Baru

```bash
python 02_retrain_model.py
```

### 4.4 Evaluasi Model

```bash
python 05_evaluate_model.py
```

Evaluasi realistis train/test split:

```bash
python 05_evaluate_model.py --train-ratio 0.7 --seed 42
```

---

## 5) Konfigurasi Penting (`config.py`)

- `FACE_DETECTION_THRESHOLD`: ambang deteksi YOLO.
- `MOBILENET_CONFIDENCE_THRESHOLD`: ambang recognized vs unknown.
- `MOBILENET_EPOCHS`: jumlah epoch training.
- `MOBILENET_LR`: learning rate.
- `MOBILENET_BATCH_SIZE`: batch size training.
- `MOBILENET_USE_AUGMENTATION`: aktif/nonaktif augmentasi.
- `MOBILENET_FREEZE_EPOCHS`: jumlah epoch awal feature extractor dibekukan.

---

## 6) Tips Tuning Cepat

1. **Recall rendah / banyak Unknown**:
   - turunkan `MOBILENET_CONFIDENCE_THRESHOLD` sedikit (mis. 0.70 -> 0.65).
2. **False accept naik**:
   - naikkan threshold (mis. 0.70 -> 0.75).
3. **Akurasi belum stabil**:
   - tambah `MOBILENET_EPOCHS` (12 -> 20), cek overfitting.
4. **Data per orang tidak seimbang**:
   - tambah foto untuk kelas minoritas; class weight sudah membantu tapi data tetap faktor utama.

---

## 7) Catatan Penting

- File model produksi saat ini: `data/mobilenetv2_face.pth`.
- Modul ArcFace (`face_encoder_arcface.py`, `face_recognizer_arcface.py`) disimpan sebagai **legacy** dan bukan pipeline utama.
- Untuk deployment stabil, pastikan pencahayaan kamera konsisten dan posisi wajah tidak terlalu jauh.
