"""
05 - Evaluate Model
Evaluasi performa model face recognition (MobileNetV2) menggunakan data faces/.
Menghasilkan metrik: Accuracy, Precision, Recall, F1-Score, FAR, FRR
beserta 95% confidence interval via bootstrap.
"""

import argparse
import cv2
import numpy as np
from pathlib import Path
import torch
from torch import nn
from torch.utils.data import DataLoader, random_split
from torchvision import datasets, transforms, models
import config
from face_recognizer_mobilenet import MobileNetV2Recognizer


IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".JPG", ".JPEG", ".PNG")


def iter_face_images(faces_dir: Path):
    for person_dir in faces_dir.iterdir():
        if not person_dir.is_dir():
            continue
        person_name = person_dir.name
        for image_path in person_dir.iterdir():
            if image_path.suffix in IMAGE_EXTENSIONS:
                yield person_name, image_path


def load_dataset(faces_dir):
    transform = transforms.Compose([
        transforms.Resize((config.MOBILENET_IMG_SIZE, config.MOBILENET_IMG_SIZE)),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ])
    return datasets.ImageFolder(faces_dir, transform=transform)


def compute_metrics(results):
    total = len(results)
    if total == 0:
        return {
            "accuracy": 0.0,
            "precision": 0.0,
            "recall": 0.0,
            "f1": 0.0,
            "far": 0.0,
            "frr": 0.0,
        }

    tp = sum(1 for r in results if r["pred"] == r["true"])
    fp = sum(1 for r in results if r["pred"] != "Unknown" and r["pred"] != r["true"])
    fn = sum(1 for r in results if r["pred"] == "Unknown")

    accuracy = tp / total
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    far = fp / total
    frr = fn / total

    return {
        "accuracy": accuracy,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "far": far,
        "frr": frr,
    }


def bootstrap_ci(results, n_boot=1000, seed=42):
    rng = np.random.default_rng(seed)
    n = len(results)
    if n == 0:
        empty = {"low": 0.0, "high": 0.0}
        return {
            "accuracy": empty,
            "precision": empty,
            "recall": empty,
            "f1": empty,
            "far": empty,
            "frr": empty,
        }

    metrics_samples = {
        "accuracy": [],
        "precision": [],
        "recall": [],
        "f1": [],
        "far": [],
        "frr": [],
    }

    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        sample = [results[i] for i in idx]
        m = compute_metrics(sample)
        for key in metrics_samples:
            metrics_samples[key].append(m[key])

    ci = {}
    for key, values in metrics_samples.items():
        low = float(np.percentile(values, 2.5))
        high = float(np.percentile(values, 97.5))
        ci[key] = {"low": low, "high": high}

    return ci


def format_percent(value):
    return f"{value * 100:.2f}%"


def train_mobilenet(train_set, class_names, epochs, batch_size, lr):
    loader = DataLoader(train_set, batch_size=batch_size, shuffle=True, num_workers=0)
    device = torch.device("cuda" if config.USE_GPU and torch.cuda.is_available() else "cpu")
    model = models.mobilenet_v2(weights=models.MobileNet_V2_Weights.DEFAULT)
    model.classifier[1] = nn.Linear(model.last_channel, len(class_names))
    model.to(device)

    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)

    for _ in range(epochs):
        model.train()
        for images, labels in loader:
            images = images.to(device)
            labels = labels.to(device)
            optimizer.zero_grad()
            outputs = model(images)
            loss = criterion(outputs, labels)
            loss.backward()
            optimizer.step()

    return model


def main():
    parser = argparse.ArgumentParser(description="Evaluate MobileNetV2 model with bootstrap CI")
    parser.add_argument("--faces-dir", default=config.FACES_DIR, help="Directory of labeled faces")
    parser.add_argument("--model-file", default=config.MODEL_FILE, help="Path to trained model file")
    parser.add_argument("--threshold", type=float, default=config.MOBILENET_CONFIDENCE_THRESHOLD, help="Softmax threshold")
    parser.add_argument("--bootstrap", type=int, default=1000, help="Bootstrap iterations for CI")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for bootstrap")
    parser.add_argument("--limit-per-person", type=int, default=0, help="Limit images per person (0 = no limit)")
    parser.add_argument(
        "--train-ratio",
        type=float,
        default=0.0,
        help="Train/test split ratio (0 = use saved model file)",
    )
    parser.add_argument("--epochs", type=int, default=2, help="Epochs when train-ratio > 0")
    args = parser.parse_args()

    faces_dir = Path(args.faces_dir)
    if not faces_dir.exists():
        raise SystemExit(f"Faces dir not found: {faces_dir}")

    results = []
    dataset = load_dataset(str(faces_dir))

    if args.train_ratio and 0.0 < args.train_ratio < 1.0:
        train_size = int(len(dataset) * args.train_ratio)
        test_size = len(dataset) - train_size
        if train_size == 0 or test_size == 0:
            train_size = max(1, len(dataset) - 1)
            test_size = len(dataset) - train_size

        train_set, test_set = random_split(
            dataset,
            [train_size, test_size],
            generator=torch.Generator().manual_seed(args.seed),
        )

        model = train_mobilenet(
            train_set,
            dataset.classes,
            args.epochs,
            batch_size=config.MOBILENET_BATCH_SIZE,
            lr=config.MOBILENET_LR,
        )

        device = torch.device("cuda" if config.USE_GPU and torch.cuda.is_available() else "cpu")
        model.eval()

        with torch.no_grad():
            for image, label in test_set:
                logits = model(image.unsqueeze(0).to(device))
                probs = torch.softmax(logits, dim=1).cpu().numpy()[0]
                best_idx = int(np.argmax(probs))
                best_prob = float(probs[best_idx])
                pred = dataset.classes[best_idx] if best_prob >= args.threshold else "Unknown"

                true_name = dataset.classes[label]
                results.append({
                    "true": true_name,
                    "pred": pred,
                    "score": best_prob,
                    "path": "",
                })
    else:
        recognizer = MobileNetV2Recognizer(args.model_file)
        if not recognizer.load_model(args.model_file):
            raise SystemExit("Model not found or empty. Train the model first with 02_retrain_model.py")

        per_person_counter = {}
        for true_name, image_path in iter_face_images(faces_dir):
            if args.limit_per_person > 0:
                count = per_person_counter.get(true_name, 0)
                if count >= args.limit_per_person:
                    continue
                per_person_counter[true_name] = count + 1

            image = cv2.imread(str(image_path))
            if image is None:
                continue

            pred, score = recognizer.recognize_face(image)
            results.append({
                "true": true_name,
                "pred": pred,
                "score": float(score),
                "path": str(image_path),
            })

    metrics = compute_metrics(results)
    ci = bootstrap_ci(results, n_boot=args.bootstrap, seed=args.seed)

    print("Metric\tValue\t95% Confidence Interval")
    print(f"Accuracy\t{format_percent(metrics['accuracy'])}\t[{format_percent(ci['accuracy']['low'])}, {format_percent(ci['accuracy']['high'])}]")
    print(f"Precision\t{format_percent(metrics['precision'])}\t[{format_percent(ci['precision']['low'])}, {format_percent(ci['precision']['high'])}]")
    print(f"Recall\t{format_percent(metrics['recall'])}\t[{format_percent(ci['recall']['low'])}, {format_percent(ci['recall']['high'])}]")
    print(f"F1-Score\t{format_percent(metrics['f1'])}\t[{format_percent(ci['f1']['low'])}, {format_percent(ci['f1']['high'])}]")
    print(f"False Accept Rate\t{format_percent(metrics['far'])}\t[{format_percent(ci['far']['low'])}, {format_percent(ci['far']['high'])}]")
    print(f"False Reject Rate\t{format_percent(metrics['frr'])}\t[{format_percent(ci['frr']['low'])}, {format_percent(ci['frr']['high'])}]")

    print("\nNotes:")
    print("- FP (False Accept) = wajah dikenali sebagai orang yang salah")
    print("- FN (False Reject) = wajah dikenali sebagai Unknown")


if __name__ == "__main__":
    main()
