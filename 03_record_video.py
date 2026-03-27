"""
03 - Rekam Video 720p
Merekam video dari kamera dan menyimpan ke file.
"""

import argparse
import os
from datetime import datetime

import cv2

import config


def _ensure_output_dir(path):
    directory = os.path.dirname(path)
    if directory and not os.path.exists(directory):
        os.makedirs(directory, exist_ok=True)


def _build_default_output_path():
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join("data", "videos", f"record_{timestamp}.mp4")


def _open_camera(index, width, height, fps):
    cap = cv2.VideoCapture(index)
    if not cap.isOpened():
        return None

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    cap.set(cv2.CAP_PROP_FPS, fps)

    return cap


def _create_writer(path, width, height, fps):
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(path, fourcc, fps, (width, height))
    return writer


def main():
    parser = argparse.ArgumentParser(description="Rekam video 720p dan simpan ke file")
    parser.add_argument("--output", default=_build_default_output_path(), help="Path output video")
    parser.add_argument("--duration", type=int, default=0, help="Durasi rekam (detik). 0 = sampai tombol q")
    parser.add_argument("--camera", type=int, default=config.CAMERA_INDEX, help="Index kamera")
    parser.add_argument("--width", type=int, default=config.FRAME_WIDTH, help="Lebar frame")
    parser.add_argument("--height", type=int, default=config.FRAME_HEIGHT, help="Tinggi frame")
    parser.add_argument("--fps", type=int, default=config.FPS, help="FPS target")
    args = parser.parse_args()

    output_path = args.output
    _ensure_output_dir(output_path)

    cap = _open_camera(args.camera, args.width, args.height, args.fps)
    if cap is None:
        print("✗ Kamera tidak bisa dibuka")
        return 1

    actual_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    actual_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    actual_fps = cap.get(cv2.CAP_PROP_FPS) or args.fps

    if actual_width != args.width or actual_height != args.height:
        print(f"⚠ Resolusi kamera diset ke {actual_width}x{actual_height} (bukan {args.width}x{args.height})")

    writer = _create_writer(output_path, actual_width, actual_height, actual_fps)
    if not writer.isOpened():
        print("✗ Gagal membuat file video")
        cap.release()
        return 1

    print("=== Rekam Video 720p ===")
    print(f"Output: {output_path}")
    print("Tekan 'q' untuk stop")

    start_time = cv2.getTickCount()
    while True:
        ret, frame = cap.read()
        if not ret:
            print("✗ Gagal membaca frame")
            break

        writer.write(frame)
        cv2.imshow("Record 720p", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

        if args.duration > 0:
            elapsed = (cv2.getTickCount() - start_time) / cv2.getTickFrequency()
            if elapsed >= args.duration:
                break

    cap.release()
    writer.release()
    cv2.destroyAllWindows()
    print("✓ Rekaman selesai")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())