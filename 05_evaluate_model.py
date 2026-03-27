"""
05 - Evaluate Model
Evaluasi performa model face recognition (ArcFace) menggunakan data faces/.
Menghasilkan metrik: Accuracy, Precision, Recall, F1-Score, FAR, FRR
beserta 95% confidence interval via bootstrap.
"""

import argparse
import cv2
import numpy as np
from pathlib import Path
import config
from face_encoder_arcface import ArcFaceEncoder
from face_recognizer_arcface import ArcFaceRecognizer


IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".JPG", ".JPEG", ".PNG")


def iter_face_images(faces_dir: Path):
    for person_dir in faces_dir.iterdir():
        if not person_dir.is_dir():
            continue
        person_name = person_dir.name
        for image_path in person_dir.iterdir():
            if image_path.suffix in IMAGE_EXTENSIONS:
                yield person_name, image_path


def collect_images_by_person(faces_dir: Path):
    per_person = {}
    for person_name, image_path in iter_face_images(faces_dir):
        per_person.setdefault(person_name, []).append(image_path)
    return per_person


def cosine_similarity(embedding, known_matrix, known_norms):
    emb_norm = np.linalg.norm(embedding)
    if emb_norm == 0:
        return None
    sims = (known_matrix @ embedding) / (known_norms * emb_norm)
    return sims


def predict_label(embedding, known_matrix, known_norms, known_names, threshold):
    if embedding is None:
        return "Unknown", 0.0
    sims = cosine_similarity(embedding, known_matrix, known_norms)
    if sims is None:
        return "Unknown", 0.0
    best_idx = int(np.argmax(sims))
    best_sim = float(sims[best_idx])
    if best_sim >= threshold:
        return known_names[best_idx], best_sim
    return "Unknown", best_sim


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


def build_embeddings(encoder, train_items):
    embeddings = []
    names = []
    for true_name, image_path in train_items:
        image = cv2.imread(str(image_path))
        if image is None:
            continue
        embedding = encoder.get_embedding(image, skip_detection=True)
        if embedding is None:
            continue
        embeddings.append(embedding)
        names.append(true_name)

    if len(embeddings) == 0:
        return None, None, None

    known_matrix = np.vstack(embeddings)
    known_norms = np.linalg.norm(known_matrix, axis=1)
    return known_matrix, known_norms, names


def split_train_test(per_person, train_ratio, rng, limit_per_person=0):
    train_items = []
    test_items = []
    skipped_people = 0

    for person, images in per_person.items():
        images_sorted = sorted(images)
        if limit_per_person > 0:
            images_sorted = images_sorted[:limit_per_person]

        if len(images_sorted) < 2:
            skipped_people += 1
            continue

        rng.shuffle(images_sorted)
        split_idx = max(1, int(len(images_sorted) * train_ratio))
        if split_idx >= len(images_sorted):
            split_idx = len(images_sorted) - 1

        train = images_sorted[:split_idx]
        test = images_sorted[split_idx:]

        train_items.extend((person, p) for p in train)
        test_items.extend((person, p) for p in test)

    return train_items, test_items, skipped_people


def main():
    parser = argparse.ArgumentParser(description="Evaluate ArcFace model with bootstrap CI")
    parser.add_argument("--faces-dir", default=config.FACES_DIR, help="Directory of labeled faces")
    parser.add_argument("--model-file", default=config.MODEL_FILE, help="Path to trained model file")
    parser.add_argument("--threshold", type=float, default=config.FACE_RECOGNITION_THRESHOLD, help="Similarity threshold")
    parser.add_argument("--bootstrap", type=int, default=1000, help="Bootstrap iterations for CI")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for bootstrap")
    parser.add_argument("--limit-per-person", type=int, default=0, help="Limit images per person (0 = no limit)")
    parser.add_argument(
        "--train-ratio",
        type=float,
        default=0.0,
        help="Train/test split ratio per person (0 = use saved model file)",
    )
    args = parser.parse_args()

    faces_dir = Path(args.faces_dir)
    if not faces_dir.exists():
        raise SystemExit(f"Faces dir not found: {faces_dir}")

    encoder = ArcFaceEncoder()
    rng = np.random.default_rng(args.seed)
    results = []

    if args.train_ratio and 0.0 < args.train_ratio < 1.0:
        per_person = collect_images_by_person(faces_dir)
        train_items, test_items, skipped_people = split_train_test(
            per_person,
            args.train_ratio,
            rng,
            limit_per_person=args.limit_per_person,
        )

        known_matrix, known_norms, known_names = build_embeddings(encoder, train_items)
        if known_matrix is None:
            raise SystemExit("No valid embeddings from train split. Add more images per person.")

        for true_name, image_path in test_items:
            image = cv2.imread(str(image_path))
            if image is None:
                continue
            embedding = encoder.get_embedding(image, skip_detection=True)
            pred, score = predict_label(embedding, known_matrix, known_norms, known_names, args.threshold)
            results.append({
                "true": true_name,
                "pred": pred,
                "score": float(score),
                "path": str(image_path),
            })

        if skipped_people > 0:
            print(f"⚠ Skipped {skipped_people} person(s) with < 2 images")
    else:
        recognizer = ArcFaceRecognizer()
        if not recognizer.load_model(args.model_file):
            raise SystemExit("Model not found or empty. Train the model first with 02_retrain_model.py")

        known_matrix = np.vstack(recognizer.known_embeddings)
        known_norms = np.linalg.norm(known_matrix, axis=1)
        known_names = recognizer.known_names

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

            embedding = encoder.get_embedding(image, skip_detection=True)
            pred, score = predict_label(embedding, known_matrix, known_norms, known_names, args.threshold)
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
