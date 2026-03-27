"""
02 - Retrain Model
Script untuk melatih ulang model MobileNetV2 dengan wajah baru yang sudah di-capture.
"""

import os
import shutil
from pathlib import Path
import config
import torch
from torch import nn
from torch.utils.data import DataLoader, random_split
from torchvision import datasets, transforms, models
from datetime import datetime
import uuid

# Import Supabase manager (optional)
try:
    from supabase_manager import SupabaseManager
    SUPABASE_ENABLED = True
except ImportError:
    SUPABASE_ENABLED = False
    print("⚠ Supabase manager tidak tersedia")

def register_jemaat_to_supabase(name):
    """
    Mendaftarkan jemaat baru ke database Supabase
    
    Args:
        name: Nama jemaat yang akan didaftarkan
        
    Returns:
        id_jemaat jika berhasil, None jika gagal
    """
    if not SUPABASE_ENABLED:
        print(f"  ⚠ Supabase tidak tersedia, skip registrasi untuk {name}")
        return None
    
    try:
        supabase = SupabaseManager()
        conn = supabase.get_connection()
        
        if not conn:
            print(f"  ✗ Gagal koneksi ke database untuk {name}")
            return None
        
        try:
            cur = conn.cursor()
            
            # Cek apakah tabel Jemaat ada
            cur.execute("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_name = 'Jemaat'
                )
            """)
            table_exists = cur.fetchone()[0]
            
            if not table_exists:
                print(f"  ⚠ Tabel Jemaat belum ada di database")
                print(f"     Jalankan: npx prisma migrate dev atau npx prisma db push")
                print(f"     Skip registrasi untuk {name}")
                cur.close()
                supabase.return_connection(conn)
                supabase.close()
                return None
            
            # Cek apakah jemaat sudah ada
            cur.execute("""
                SELECT id_jemaat FROM "Jemaat" 
                WHERE LOWER(name) = LOWER(%s)
                LIMIT 1
            """, (name,))
            
            result = cur.fetchone()
            
            if result:
                id_jemaat = result[0]
                print(f"  ✓ {name} sudah terdaftar (ID: {id_jemaat})")
                cur.close()
                supabase.return_connection(conn)
                supabase.close()
                return id_jemaat
            
            # Jemaat belum ada, minta data lengkap
            print(f"\n--- Registrasi Jemaat Baru: {name} ---")
            print("  (Tekan Enter untuk gunakan nilai default)")
            
            # Input data jemaat
            jabatan = input("  Jabatan [Jemaat]: ").strip() or "Jemaat"
            status = input("  Status [Aktif]: ").strip() or "Aktif"
            
            # Tanggal lahir
            tgl_lahir_str = input("  Tanggal Lahir (YYYY-MM-DD) [2000-01-01]: ").strip() or "2000-01-01"
            try:
                tanggal_lahir = datetime.strptime(tgl_lahir_str, "%Y-%m-%d")
                # Hitung umur
                today = datetime.now()
                age = today.year - tanggal_lahir.year - ((today.month, today.day) < (tanggal_lahir.month, tanggal_lahir.day))
            except ValueError:
                print("    Format salah, gunakan default: 2000-01-01")
                tanggal_lahir = datetime(2000, 1, 1)
                age = datetime.now().year - 2000
            
            gender_input = input("  Gender (L/P) [L]: ").strip().upper() or "L"
            gender = "Laki-laki" if gender_input == "L" else "Perempuan"
            
            email = input(f"  Email [{name.lower().replace(' ', '.')}@gki.com]: ").strip() or f"{name.lower().replace(' ', '.')}@gki.com"
            handphone = input("  No. HP [0000000000]: ").strip() or "0000000000"
            
            # Generate ID
            id_jemaat = str(uuid.uuid4())
            
            # Insert ke database
            cur.execute("""
                INSERT INTO "Jemaat" 
                (id_jemaat, name, jabatan, status, tanggal_lahir, gender, email, "dateOfBirth", age, handphone)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                id_jemaat,
                name,
                jabatan,
                status,
                tanggal_lahir,
                gender,
                email,
                tanggal_lahir,  # dateOfBirth sama dengan tanggal_lahir
                age,
                handphone
            ))
            
            conn.commit()
            print(f"  ✓ {name} berhasil didaftarkan ke database (ID: {id_jemaat})")
            
            cur.close()
            supabase.return_connection(conn)
            supabase.close()
            
            return id_jemaat
            
        except Exception as e:
            print(f"  ✗ Error saat registrasi {name}: {e}")
            conn.rollback()
            supabase.return_connection(conn)
            return None
            
    except Exception as e:
        print(f"  ✗ Error koneksi Supabase untuk {name}: {e}")
        return None

def move_unknown_to_faces():
    """
    Pindahkan folder dari unknown ke faces setelah diberi nama
    """
    print("=== Pindahkan Wajah Unknown ke Dataset ===\n")
    
    if not os.path.exists(config.UNKNOWN_DIR):
        print(f"⚠ Direktori {config.UNKNOWN_DIR} tidak ditemukan")
        return
    
    unknown_folders = [f for f in Path(config.UNKNOWN_DIR).iterdir() if f.is_dir()]
    
    if len(unknown_folders) == 0:
        print("Tidak ada wajah unknown yang perlu diproses")
        return
    
    print(f"Ditemukan {len(unknown_folders)} folder wajah unknown:\n")
    
    for idx, folder in enumerate(unknown_folders, 1):
        print(f"{idx}. {folder.name}")
    
    print("\nPilihan:")
    print("1. Proses satu per satu (beri nama)")
    print("2. Proses semua (gunakan nama folder existing)")
    print("3. Skip / Keluar")
    
    choice = input("\nPilihan (1/2/3): ").strip()
    
    if choice == "1":
        # Proses satu per satu
        for folder in unknown_folders:
            print(f"\nFolder: {folder.name}")
            print(f"Jumlah foto: {len(list(folder.glob('*.jpg')))}")
            
            action = input("Aksi (n=beri nama, s=skip, q=quit): ").strip().lower()
            
            if action == 'q':
                break
            elif action == 's':
                continue
            elif action == 'n':
                new_name = input("Nama orang: ").strip()
                if new_name:
                    dest = Path(config.FACES_DIR) / new_name
                    
                    # Jika folder sudah ada, pindahkan file ke dalamnya
                    if dest.exists():
                        for img in folder.glob('*.jpg'):
                            shutil.copy2(img, dest)
                        shutil.rmtree(folder)
                        print(f"✓ Foto ditambahkan ke {new_name}")
                    else:
                        shutil.move(str(folder), str(dest))
                        print(f"✓ Folder dipindahkan sebagai {new_name}")
    
    elif choice == "2":
        # Proses semua
        for folder in unknown_folders:
            dest = Path(config.FACES_DIR) / folder.name
            
            if dest.exists():
                for img in folder.glob('*.jpg'):
                    shutil.copy2(img, dest)
                shutil.rmtree(folder)
                print(f"✓ {folder.name}: foto ditambahkan")
            else:
                shutil.move(str(folder), str(dest))
                print(f"✓ {folder.name}: folder dipindahkan")
    
    print("\n✓ Selesai memproses wajah unknown")

def _build_transforms(train=True):
    if train and config.MOBILENET_USE_AUGMENTATION:
        return transforms.Compose([
            transforms.Resize((config.MOBILENET_IMG_SIZE, config.MOBILENET_IMG_SIZE)),
            transforms.RandomHorizontalFlip(p=0.5),
            transforms.RandomRotation(10),
            transforms.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.1),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ])

    return transforms.Compose([
        transforms.Resize((config.MOBILENET_IMG_SIZE, config.MOBILENET_IMG_SIZE)),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ])


def _compute_class_weights(dataset):
    counts = [0 for _ in dataset.classes]
    for _, label in dataset.samples:
        counts[label] += 1
    total = sum(counts)
    weights = [total / max(1, c) for c in counts]
    return torch.tensor(weights, dtype=torch.float)


def retrain_model():
    """Latih ulang model dengan MobileNetV2"""
    print("\n=== Melatih Ulang Model (MobileNetV2) ===\n")

    if not os.path.exists(config.FACES_DIR):
        print(f"⚠ Direktori {config.FACES_DIR} tidak ditemukan")
        return False

    train_transform = _build_transforms(train=True)
    val_transform = _build_transforms(train=False)

    dataset = datasets.ImageFolder(config.FACES_DIR, transform=train_transform)
    if len(dataset) == 0:
        print("\n⚠ Dataset kosong, tidak ada gambar untuk training")
        return False

    num_classes = len(dataset.classes)
    if num_classes < 1:
        print("\n⚠ Tidak ada kelas yang valid")
        return False

    train_size = int(len(dataset) * config.MOBILENET_TRAIN_RATIO)
    val_size = len(dataset) - train_size
    if train_size == 0 or val_size == 0:
        train_size = max(1, len(dataset) - 1)
        val_size = len(dataset) - train_size

    train_set, val_set = random_split(
        dataset,
        [train_size, val_size],
        generator=torch.Generator().manual_seed(42),
    )

    val_set.dataset.transform = val_transform

    train_loader = DataLoader(
        train_set,
        batch_size=config.MOBILENET_BATCH_SIZE,
        shuffle=True,
        num_workers=0,
    )
    val_loader = DataLoader(
        val_set,
        batch_size=config.MOBILENET_BATCH_SIZE,
        shuffle=False,
        num_workers=0,
    )

    device = torch.device("cuda" if config.USE_GPU and torch.cuda.is_available() else "cpu")

    model = models.mobilenet_v2(weights=models.MobileNet_V2_Weights.DEFAULT)
    model.classifier[1] = nn.Linear(model.last_channel, num_classes)
    model.to(device)

    class_weights = _compute_class_weights(dataset).to(device)
    criterion = nn.CrossEntropyLoss(weight=class_weights, label_smoothing=config.MOBILENET_LABEL_SMOOTHING)
    optimizer = torch.optim.Adam(
        model.parameters(),
        lr=config.MOBILENET_LR,
        weight_decay=config.MOBILENET_WEIGHT_DECAY,
    )
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="max", factor=0.5, patience=2)

    if config.MOBILENET_FREEZE_EPOCHS > 0:
        for param in model.features.parameters():
            param.requires_grad = False

    for epoch in range(config.MOBILENET_EPOCHS):
        if epoch == config.MOBILENET_FREEZE_EPOCHS:
            for param in model.features.parameters():
                param.requires_grad = True

        model.train()
        running_loss = 0.0
        correct = 0
        total = 0

        for images, labels in train_loader:
            images = images.to(device)
            labels = labels.to(device)

            optimizer.zero_grad()
            outputs = model(images)
            loss = criterion(outputs, labels)
            loss.backward()
            optimizer.step()

            running_loss += loss.item() * images.size(0)
            _, preds = torch.max(outputs, 1)
            correct += (preds == labels).sum().item()
            total += labels.size(0)

        train_loss = running_loss / max(1, total)
        train_acc = correct / max(1, total)

        model.eval()
        val_correct = 0
        val_total = 0
        with torch.no_grad():
            for images, labels in val_loader:
                images = images.to(device)
                labels = labels.to(device)
                outputs = model(images)
                _, preds = torch.max(outputs, 1)
                val_correct += (preds == labels).sum().item()
                val_total += labels.size(0)

        val_acc = val_correct / max(1, val_total)
        scheduler.step(val_acc)

        print(
            f"Epoch {epoch + 1}/{config.MOBILENET_EPOCHS} "
            f"- Loss: {train_loss:.4f} "
            f"- Train Acc: {train_acc:.2%} "
            f"- Val Acc: {val_acc:.2%}"
        )

    os.makedirs(config.DATA_DIR, exist_ok=True)
    torch.save(
        {
            "state_dict": model.state_dict(),
            "class_names": dataset.classes,
            "img_size": config.MOBILENET_IMG_SIZE,
        },
        config.MODEL_FILE,
    )

    print(f"\n✓ Model berhasil dilatih ulang dan disimpan: {config.MODEL_FILE}")

    if SUPABASE_ENABLED:
        print("\n=== Registrasi Jemaat ke Database ===\n")
        unique_names = set(dataset.classes)

        registered_count = 0
        for name in unique_names:
            if register_jemaat_to_supabase(name):
                registered_count += 1

        if registered_count > 0:
            print(f"\n✓ Berhasil registrasi {registered_count} jemaat")
        else:
            print("\n⚠ Tidak ada jemaat yang diregistrasi (database belum siap atau sudah terdaftar)")

    return True

def main():
    print("=== Retrain Model - GKI Karawaci ===\n")
    print("Script ini akan:")
    print("1. Memproses wajah unknown (pindah ke dataset)")
    print("2. Melatih ulang model dengan data terbaru\n")
    
    proceed = input("Lanjutkan? (y/n): ").strip().lower()
    if proceed != 'y':
        print("Dibatalkan")
        return
    
    # Step 1: Proses unknown faces
    move_unknown_to_faces()
    
    # Step 2: Retrain model
    if retrain_model():
        print("\n" + "="*50)
        print("Model siap digunakan!")
        print("Jalankan 01_main_system.py untuk memulai sistem")
        print("="*50)

if __name__ == "__main__":
    main()
