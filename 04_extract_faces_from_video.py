"""
04 - Extract Faces From Video
Ekstrak wajah dari video tanpa database.
Simpan maksimal 5 frame per orang (tracking berbasis posisi).
"""

import argparse
import os
from pathlib import Path

import cv2

import config
from face_detector_yolo import YOLOFaceDetector
from unknown_face_collector import UnknownFaceCollector


def _list_videos(video_dir):
    patterns = ("*.mp4", "*.avi", "*.mov", "*.mkv")
    videos = []
    for pattern in patterns:
        videos.extend(Path(video_dir).glob(pattern))
    return sorted(videos)


def _match_tracking(center_x, center_y, unknown_tracking, max_distance):
    closest_key = None
    min_distance = max_distance
    for key, data in unknown_tracking.items():
        old_x, old_y = data["center"]
        distance = ((center_x - old_x) ** 2 + (center_y - old_y) ** 2) ** 0.5
        if distance < min_distance:
            min_distance = distance
            closest_key = key
    return closest_key


def _cleanup_tracking(unknown_tracking, collector, timeout_sec, current_time):
    to_remove = []
    for key, data in unknown_tracking.items():
        if data["last_seen"] + timeout_sec < current_time:
            collector.cancel_capture(data["person_id"])
            to_remove.append(key)
    for key in to_remove:
        del unknown_tracking[key]


def process_video(video_path, output_dir, max_seconds, distance_threshold, show_preview):
    print(f"\n=== Proses Video: {video_path.name} ===")
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        print("✗ Gagal membuka video")
        return

    detector = YOLOFaceDetector()
    collector = UnknownFaceCollector()
    collector.unknown_dir = output_dir

    unknown_tracking = {}
    person_counter = 0
    max_msec = max_seconds * 1000

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        current_msec = cap.get(cv2.CAP_PROP_POS_MSEC)
        if max_seconds > 0 and current_msec >= max_msec:
            break

        face_locations = detector.detect_faces(frame)
        current_time = current_msec / 1000.0

        for face_location in face_locations:
            top, right, bottom, left = face_location
            center_x = (left + right) // 2
            center_y = (top + bottom) // 2

            closest_key = _match_tracking(center_x, center_y, unknown_tracking, distance_threshold)

            if closest_key:
                tracking = unknown_tracking[closest_key]
                person_id = tracking["person_id"]
                tracking["center"] = (center_x, center_y)
                tracking["last_seen"] = current_time
                tracking["current_time"] = current_time
            else:
                person_id = f"{video_path.stem}_{person_counter}"
                person_counter += 1
                collector.start_capture(person_id)
                unknown_tracking[person_id] = {
                    "person_id": person_id,
                    "center": (center_x, center_y),
                    "last_seen": current_time,
                    "current_time": current_time,
                }

            collector.add_frame(person_id, frame, face_location)

            if collector.is_capture_complete(person_id):
                collector.save_captured_faces(person_id, name=person_id)
                del unknown_tracking[person_id]

            if show_preview:
                cv2.rectangle(frame, (left, top), (right, bottom), (52, 152, 219), 2)

        if show_preview:
            cv2.imshow("Extract Faces", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

        _cleanup_tracking(unknown_tracking, collector, timeout_sec=3, current_time=current_time)

    cap.release()
    if show_preview:
        cv2.destroyAllWindows()
    print("✓ Selesai")


def main():
    parser = argparse.ArgumentParser(description="Ekstrak wajah dari video (tanpa database)")
    parser.add_argument("--video-dir", default="data/videos", help="Folder video input")
    parser.add_argument("--output-dir", default=config.UNKNOWN_DIR, help="Folder output wajah")
    parser.add_argument("--max-seconds", type=int, default=120, help="Durasi maksimum per video (detik)")
    parser.add_argument("--distance", type=int, default=80, help="Threshold jarak tracking (pixel)")
    parser.add_argument("--no-preview", action="store_true", help="Jalankan tanpa GUI preview")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    videos = _list_videos(args.video_dir)

    if not videos:
        print(f"✗ Tidak ada video di {args.video_dir}")
        return 1

    for video in videos:
        process_video(video, args.output_dir, args.max_seconds, args.distance, show_preview=not args.no_preview)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())