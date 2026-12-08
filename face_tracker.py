"""
AI Face Tracking & Smart Auto-Reframe for Prime Pulse Clips
Powered by OpenCV YuNet Deep Learning Face Detector
Automatically tracks creator (Speed, Ronaldo, MrBeast, Kai Cenat) and dynamically centers
the 9:16 / 1:1 camera crop on their face, eliminating black bars and awkward off-center cuts.
"""

import os
import threading
import cv2
import numpy as np
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "output" / "models" / "face_detection_yunet.onnx"

_THREAD_DETECTORS = threading.local()


def get_face_detector(width=480, height=270):
    detector = getattr(_THREAD_DETECTORS, "yunet", None)
    if detector is None:
        if not MODEL_PATH.exists():
            return None
        try:
            detector = cv2.FaceDetectorYN_create(str(MODEL_PATH), "", (width, height))
            _THREAD_DETECTORS.yunet = detector
        except Exception as e:
            print(f"[face_tracker] YuNet initialization error: {e}")
            return None
    else:
        try:
            detector.setInputSize((width, height))
        except Exception:
            pass
    return detector

def analyze_video_faces(video_path, sample_count=20):
    """
    Samples frames uniformly across the video, detects all faces, and returns:
    - primary_x, primary_y: median normalized coordinates of the main speaker
    - is_two_speaker: True if two distinct left/right speakers appear consistently
    - left_x, right_x: normalized X centers for left & right speakers
    """
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return {"primary_x": 0.5, "primary_y": 0.35, "is_two_speaker": False, "left_x": 0.25, "right_x": 0.75}

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    orig_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    orig_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    if total_frames <= 0 or orig_w <= 0 or orig_h <= 0:
        cap.release()
        return {"primary_x": 0.5, "primary_y": 0.35, "is_two_speaker": False, "left_x": 0.25, "right_x": 0.75}

    det_w, det_h = 480, 270
    detector = get_face_detector(det_w, det_h)
    if detector is None:
        cap.release()
        return {"primary_x": 0.5, "primary_y": 0.35, "is_two_speaker": False, "left_x": 0.25, "right_x": 0.75}

    step = max(1, total_frames // sample_count)
    detected_xs, detected_ys = [], []
    left_xs, right_xs = [], []
    dual_frames = 0

    for i in range(0, total_frames, step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ret, frame = cap.read()
        if not ret or frame is None:
            continue
        try:
            small_frame = cv2.resize(frame, (det_w, det_h))
            _, faces = detector.detect(small_frame)
            if faces is not None and len(faces) > 0:
                best_face = max(faces, key=lambda f: f[2] * f[3])
                fx = (best_face[0] + best_face[2] / 2.0) / det_w
                fy = (best_face[1] + best_face[3] / 2.0) / det_h
                detected_xs.append(fx)
                detected_ys.append(fy)

                if len(faces) >= 2:
                    sorted_faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)[:2]
                    c1 = (sorted_faces[0][0] + sorted_faces[0][2] / 2.0) / det_w
                    c2 = (sorted_faces[1][0] + sorted_faces[1][2] / 2.0) / det_w
                    lx, rx = min(c1, c2), max(c1, c2)
                    if rx - lx >= 0.25:
                        dual_frames += 1
                        left_xs.append(lx)
                        right_xs.append(rx)
        except Exception:
            pass

    cap.release()

    primary_x = float(np.median(detected_xs)) if detected_xs else 0.5
    primary_y = float(np.median(detected_ys)) if detected_ys else 0.35
    is_two_speaker = dual_frames >= max(3, sample_count // 4)
    left_x = float(np.median(left_xs)) if left_xs else 0.25
    right_x = float(np.median(right_xs)) if right_xs else 0.75

    if detected_xs:
        print(
            f"[face_tracker] Analyzed {len(detected_xs)} face frames: "
            f"X={primary_x*100:.1f}%, Y={primary_y*100:.1f}%, two_speaker={is_two_speaker}"
        )
    return {
        "primary_x": primary_x,
        "primary_y": primary_y,
        "is_two_speaker": is_two_speaker,
        "left_x": left_x,
        "right_x": right_x,
    }


def compute_video_face_center(video_path, sample_count=20):
    """Returns median normalized focal coordinates [0.0 - 1.0] for the primary face."""
    analysis = analyze_video_faces(video_path, sample_count=sample_count)
    return analysis["primary_x"], analysis["primary_y"]

def get_smart_crop_filter(video_path, target_width=1080, target_height=960):
    """
    Computes optimal FFmpeg crop filter centered on the creator's face.
    Output fits target_width x target_height with ZERO black bars.
    """
    cap = cv2.VideoCapture(str(video_path))
    orig_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1920
    orig_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 1080
    cap.release()

    norm_x, norm_y = compute_video_face_center(video_path)

    # Calculate crop dimensions to match target aspect ratio (e.g. 1080/960 = 1.125)
    target_aspect = target_width / target_height
    orig_aspect = orig_w / orig_h

    if orig_aspect > target_aspect:
        # Video is wider than target aspect: crop sides (always even dims)
        crop_h = orig_h - (orig_h % 2)
        crop_w = int(orig_h * target_aspect)
        crop_w = min(orig_w - (orig_w % 2), max(2, crop_w - (crop_w % 2)))
        
        # Center horizontally on face
        face_pixel_x = int(norm_x * orig_w)
        crop_x = face_pixel_x - (crop_w // 2)
        crop_x = max(0, min(orig_w - crop_w, crop_x))
        crop_y = 0
    else:
        # Video is taller than target aspect: crop top/bottom (always even dims within bounds)
        crop_w = orig_w - (orig_w % 2)
        crop_h = int(orig_w / target_aspect)
        crop_h = min(orig_h - (orig_h % 2), max(2, crop_h - (crop_h % 2)))
        
        # Center vertically on face
        face_pixel_y = int(norm_y * orig_h)
        crop_y = face_pixel_y - (crop_h // 2)
        crop_y = max(0, min(orig_h - crop_h, crop_y))
        crop_x = 0

    crop_filter = f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y},scale={target_width}:{target_height}"
    print(f"[face_tracker] Generated smart crop filter: {crop_filter}")
    return crop_filter


def _detect_motion_centroid(prev_gray, curr_gray):
    """
    'Reframe Anything' Motion/Saliency Fallback:
    When no human face is visible (sports, gameplay, product shots, hands),
    finds the dominant moving subject's normalized (x, y) center via frame difference.
    """
    if prev_gray is None or curr_gray is None:
        return None
    try:
        diff = cv2.absdiff(prev_gray, curr_gray)
        _, thresh = cv2.threshold(diff, 22, 255, cv2.THRESH_BINARY)
        thresh = cv2.dilate(thresh, None, iterations=2)
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return None
        largest = max(contours, key=cv2.contourArea)
        h, w = curr_gray.shape[:2]
        if cv2.contourArea(largest) < (w * h * 0.004):
            return None
        x, y, cw, ch = cv2.boundingRect(largest)
        return (x + cw / 2.0) / float(w), (y + ch / 2.0) / float(h)
    except Exception:
        return None


def _sample_timeline_faces(video_path, interval_sec=2.0, max_samples=18):
    """
    Samples frames at regular time intervals and returns:
    - timeline: list of (t_sec, norm_x, norm_y) using Face Detection + Motion Saliency fallback
    - is_two_speaker, left_x, right_x
    """
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return [], False, 0.25, 0.75

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    orig_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    orig_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if total_frames <= 0 or orig_w <= 0 or orig_h <= 0:
        cap.release()
        return [], False, 0.25, 0.75

    duration = total_frames / fps
    det_w, det_h = 480, 270
    detector = get_face_detector(det_w, det_h)

    step_sec = max(interval_sec, duration / max_samples) if duration > max_samples * interval_sec else interval_sec
    timeline = []
    left_xs, right_xs = [], []
    dual_frames = 0
    sample_count = 0

    t = 0.0
    last_x, last_y = 0.5, 0.35
    prev_gray = None
    while t < duration and sample_count < max_samples:
        frame_idx = min(total_frames - 1, int(t * fps))
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ret, frame = cap.read()
        if not ret or frame is None:
            t += step_sec
            continue
        sample_count += 1
        try:
            small_frame = cv2.resize(frame, (det_w, det_h))
            curr_gray = cv2.GaussianBlur(cv2.cvtColor(small_frame, cv2.COLOR_BGR2GRAY), (11, 11), 0)
            faces = None
            if detector is not None:
                _, faces = detector.detect(small_frame)

            if faces is not None and len(faces) > 0:
                best_face = max(faces, key=lambda f: f[2] * f[3])
                fx = (best_face[0] + best_face[2] / 2.0) / det_w
                fy = (best_face[1] + best_face[3] / 2.0) / det_h
                last_x, last_y = fx, fy
                timeline.append((round(t, 2), fx, fy))

                if len(faces) >= 2:
                    sorted_faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)[:2]
                    c1 = (sorted_faces[0][0] + sorted_faces[0][2] / 2.0) / det_w
                    c2 = (sorted_faces[1][0] + sorted_faces[1][2] / 2.0) / det_w
                    lx, rx = min(c1, c2), max(c1, c2)
                    if rx - lx >= 0.25:
                        dual_frames += 1
                        left_xs.append(lx)
                        right_xs.append(rx)
            else:
                motion_pt = _detect_motion_centroid(prev_gray, curr_gray)
                if motion_pt is not None:
                    last_x, last_y = motion_pt
                timeline.append((round(t, 2), last_x, last_y))
            prev_gray = curr_gray
        except Exception:
            timeline.append((round(t, 2), last_x, last_y))
        t += step_sec

    cap.release()
    is_two_speaker = dual_frames >= max(3, sample_count // 4)
    left_x = float(np.median(left_xs)) if left_xs else 0.25
    right_x = float(np.median(right_xs)) if right_xs else 0.75
    return timeline, is_two_speaker, left_x, right_x


def _build_piecewise_x_expr(points):
    """
    Builds a smooth FFmpeg expression for crop X over time `t`.
    - Deadband (< 35px): holds steady to avoid micro-jitter.
    - Shot cut (> 25% width jump): snaps immediately instead of panning across empty space.
    - Medium movement: smoothly interpolates between keyframes.
    """
    if len(points) <= 1:
        return str(points[0][1] if points else 0)

    # Apply deadband stabilization
    clean = [points[0]]
    for t_val, x_val in points[1:]:
        prev_x = clean[-1][1]
        if abs(x_val - prev_x) < 35:
            clean.append((t_val, prev_x))
        else:
            clean.append((t_val, x_val))

    expr = str(clean[-1][1])
    for idx in range(len(clean) - 2, -1, -1):
        t0, x0 = clean[idx]
        t1, x1 = clean[idx + 1]
        dt = max(0.05, t1 - t0)
        if x0 == x1 or abs(x1 - x0) > 320:
            seg_expr = str(x0)
        else:
            seg_expr = f"({x0}+({x1-x0})*(t-{t0})/{dt:.2f})"
        expr = f"if(lt(t,{t1}),{seg_expr},{expr})"
    return expr


def get_auto_reframe_filter(video_path, target_width=1080, target_height=1920):
    """
    Opus-style Dynamic Auto-Reframe:
    - If 2 distinct speakers are detected (e.g. podcast/interview), stacks them in a crisp 50/50 split-screen.
    - Otherwise builds a shot-by-shot dynamic panning crop that follows the active speaker.
    """
    cap = cv2.VideoCapture(str(video_path))
    orig_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1920
    orig_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 1080
    cap.release()

    timeline, is_two_speaker, left_x, right_x = _sample_timeline_faces(video_path, interval_sec=2.0, max_samples=18)
    if is_two_speaker and orig_w > orig_h:
        half_h = target_height // 2
        panel_aspect = target_width / half_h
        crop_h = orig_h - (orig_h % 2)
        crop_w = min(orig_w - (orig_w % 2), int(orig_h * panel_aspect))
        crop_w = max(2, crop_w - (crop_w % 2))

        lx = max(0, min(orig_w - crop_w, int(left_x * orig_w) - crop_w // 2))
        rx = max(0, min(orig_w - crop_w, int(right_x * orig_w) - crop_w // 2))

        dual_filter = (
            f"split=2[hl_l][hl_r];"
            f"[hl_l]crop={crop_w}:{crop_h}:{lx}:0,scale={target_width}:{half_h}[hl_top];"
            f"[hl_r]crop={crop_w}:{crop_h}:{rx}:0,scale={target_width}:{half_h}[hl_bot];"
            f"[hl_top][hl_bot]vstack=inputs=2"
        )
        print("[face_tracker] Dual-speaker podcast detected -> 50/50 Split-Screen Reframe")
        return dual_filter

    target_aspect = target_width / target_height
    orig_aspect = orig_w / orig_h
    if orig_aspect > target_aspect and timeline:
        crop_h = orig_h - (orig_h % 2)
        crop_w = int(orig_h * target_aspect)
        crop_w = min(orig_w - (orig_w % 2), max(2, crop_w - (crop_w % 2)))
        points = []
        for t_val, nx, _ in timeline:
            px = max(0, min(orig_w - crop_w, int(nx * orig_w) - (crop_w // 2)))
            points.append((t_val, px))
        x_expr = _build_piecewise_x_expr(points)
        dyn_filter = f"crop={crop_w}:{crop_h}:x='{x_expr}':y=0,scale={target_width}:{target_height}"
        print(f"[face_tracker] Dynamic speaker tracking enabled ({len(points)} keyframes)")
        return dyn_filter

    return get_smart_crop_filter(video_path, target_width=target_width, target_height=target_height)

if __name__ == "__main__":
    import sys
    test_v = sys.argv[1] if len(sys.argv) > 1 else "workspace/youtube_factory/output/test_slice.mp4"
    print("Filter:", get_smart_crop_filter(test_v))
