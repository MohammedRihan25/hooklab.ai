"""
AI Face Tracking & Smart Auto-Reframe for Prime Pulse Clips
Powered by OpenCV YuNet Deep Learning Face Detector
Automatically tracks creator (Speed, Ronaldo, MrBeast, Kai Cenat) and dynamically centers
the 9:16 / 1:1 camera crop on their face, eliminating black bars and awkward off-center cuts.
"""

import os
import cv2
import numpy as np
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "output" / "models" / "face_detection_yunet.onnx"

_YUNET_DETECTOR = None

def get_face_detector(width=640, height=360):
    global _YUNET_DETECTOR
    if _YUNET_DETECTOR is None:
        if not MODEL_PATH.exists():
            print("[face_tracker] YuNet model not found, falling back to center crop.")
            return None
        _YUNET_DETECTOR = cv2.FaceDetectorYN_create(str(MODEL_PATH), "", (width, height))
    else:
        _YUNET_DETECTOR.setInputSize((width, height))
    return _YUNET_DETECTOR

def compute_video_face_center(video_path, sample_count=20):
    """
    Samples frames uniformly across video, detects primary face,
    and returns median normalized X and Y focal coordinates [0.0 - 1.0].
    """
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return 0.5, 0.4  # Fallback to upper center

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    orig_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    orig_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    if total_frames <= 0 or orig_w <= 0 or orig_h <= 0:
        cap.release()
        return 0.5, 0.4

    detector = get_face_detector(orig_w, orig_h)
    if detector is None:
        cap.release()
        return 0.5, 0.4

    step = max(1, total_frames // sample_count)
    detected_xs = []
    detected_ys = []

    for i in range(0, total_frames, step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ret, frame = cap.read()
        if not ret or frame is None:
            continue

        try:
            _, faces = detector.detect(frame)
            if faces is not None and len(faces) > 0:
                # Pick the largest face (closest to camera)
                best_face = max(faces, key=lambda f: f[2] * f[3])
                fx = best_face[0] + best_face[2] / 2.0
                fy = best_face[1] + best_face[3] / 2.0
                detected_xs.append(fx / orig_w)
                detected_ys.append(fy / orig_h)
        except Exception:
            pass

    cap.release()

    if detected_xs and detected_ys:
        median_x = float(np.median(detected_xs))
        median_y = float(np.median(detected_ys))
        print(f"[face_tracker] Tracked face focal center: X={median_x*100:.1f}%, Y={median_y*100:.1f}% ({len(detected_xs)} samples)")
        return median_x, median_y

    print("[face_tracker] No faces detected in sample frames. Using center 50%.")
    return 0.5, 0.4

def get_smart_crop_filter(video_path, target_width=1080, target_height=960):
    """
    Computes optimal FFmpeg crop filter centered on the creator's face.
    Output fits target_width x target_height.
    """
    cap = cv2.VideoCapture(str(video_path))
    orig_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1920
    orig_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 1080
    cap.release()

    norm_x, norm_y = compute_video_face_center(video_path)

    # Calculate crop dimensions to match target aspect ratio
    target_aspect = target_width / target_height
    orig_aspect = orig_w / orig_h

    if orig_aspect > target_aspect:
        # Video is wider than target aspect: crop sides
        crop_h = orig_h
        crop_w = int(orig_h * target_aspect)
        
        # Center horizontally on face
        face_pixel_x = int(norm_x * orig_w)
        crop_x = face_pixel_x - (crop_w // 2)
        crop_x = max(0, min(orig_w - crop_w, crop_x))
        crop_y = 0
    else:
        # Video is taller than target aspect: crop top/bottom
        crop_w = orig_w
        crop_h = int(orig_w / target_aspect)
        
        # Center vertically on face
        face_pixel_y = int(norm_y * orig_h)
        crop_y = face_pixel_y - (crop_h // 2)
        crop_y = max(0, min(orig_h - crop_h, crop_y))
        crop_x = 0

    crop_filter = f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y},scale={target_width}:{target_height}"
    print(f"[face_tracker] Generated smart crop filter: {crop_filter}")
    return crop_filter

if __name__ == "__main__":
    import sys
    test_v = sys.argv[1] if len(sys.argv) > 1 else "workspace/youtube_factory/output/test_slice.mp4"
    print("Filter:", get_smart_crop_filter(test_v))
