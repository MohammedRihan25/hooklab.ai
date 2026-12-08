"""
HookLab Job Progress & ETA Tracker
Supports per-user isolated job tracking via explicit `user_id` or thread-local context
so Customer A never sees or blocks Customer B's clipping jobs.
"""

import time
import json
import threading
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STATUS_DIR = BASE_DIR / "output" / "jobs"
STATUS_DIR.mkdir(parents=True, exist_ok=True)

_LOCK = threading.Lock()
_THREAD_CTX = threading.local()

DEFAULT_STATE = {
    "is_running": False,
    "job_id": None,
    "job_type": "idle",
    "source_title": "",
    "total_clips": 0,
    "current_clip": 0,
    "stage": "idle",
    "stage_label": "Standing by.",
    "sub_step": "",
    "progress_pct": 0,
    "start_time": None,
    "elapsed_seconds": 0,
    "estimated_remaining_seconds": 0,
    "eta_display": "--:--",
    "eta_clock": "--:--",
    "completed_clips": [],
    "error": None,
}

_JOBS_BY_KEY: dict[str, dict] = {}


def set_thread_user(user_id):
    _THREAD_CTX.user_id = user_id


def _key(user_id=None) -> str:
    uid = user_id if user_id is not None else getattr(_THREAD_CTX, "user_id", None)
    return f"user_{int(uid)}" if uid is not None else "local"


def _status_file(key: str) -> Path:
    return STATUS_DIR / f"job_{key}.json"


def _load_state(key: str) -> dict:
    sf = _status_file(key)
    state = _JOBS_BY_KEY.setdefault(key, dict(DEFAULT_STATE))
    if sf.exists():
        try:
            with open(sf, "r", encoding="utf-8") as f:
                disk = json.load(f)
                if isinstance(disk, dict):
                    state.update(disk)
        except Exception:
            pass
    return state


def _save_state(key: str, state: dict):
    try:
        sf = _status_file(key)
        sf.parent.mkdir(parents=True, exist_ok=True)
        with open(sf, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
    except Exception:
        pass


def format_duration(seconds):
    seconds = max(0, int(seconds))
    mins = seconds // 60
    secs = seconds % 60
    if mins >= 60:
        hrs = mins // 60
        mins = mins % 60
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def _clear_stale_startup_jobs():
    """Clears leftover is_running flags on disk from prior server crashes/restarts."""
    try:
        for sf in STATUS_DIR.glob("job_*.json"):
            try:
                data = json.loads(sf.read_text(encoding="utf-8"))
                if isinstance(data, dict) and data.get("is_running"):
                    data["is_running"] = False
                    data["stage"] = "error"
                    data["error"] = "Interrupted by server restart"
                    sf.write_text(json.dumps(data, indent=2), encoding="utf-8")
            except Exception:
                pass
    except Exception:
        pass


_clear_stale_startup_jobs()


def try_start_job(job_type="batch_clipping", total_clips=10, source_title="Video", user_id=None):
    """Atomically checks if a job is already running and starts a new job if idle."""
    with _LOCK:
        k = _key(user_id)
        existing = _load_state(k)
        if existing.get("is_running") and existing.get("start_time"):
            sf = _status_file(k)
            is_stale = False
            if sf.exists():
                try:
                    is_stale = (time.time() - sf.stat().st_mtime) > 300
                except Exception:
                    is_stale = False
            if not is_stale:
                return False, dict(existing)

        now = time.time()
        initial_remaining = max(1, total_clips) * 32
        eta_dt = datetime.now() + timedelta(seconds=initial_remaining)
        state = {
            "is_running": True,
            "job_id": f"job_{k}_{int(now)}",
            "job_type": job_type,
            "source_title": source_title,
            "total_clips": max(1, total_clips),
            "current_clip": 1,
            "stage": "downloading",
            "stage_label": f"Preparing {total_clips} clip(s)...",
            "sub_step": "Downloading & analyzing video stream",
            "progress_pct": 4,
            "start_time": now,
            "elapsed_seconds": 0,
            "estimated_remaining_seconds": initial_remaining,
            "eta_display": format_duration(initial_remaining),
            "eta_clock": eta_dt.strftime("%I:%M %p"),
            "completed_clips": [],
            "error": None,
        }
        _JOBS_BY_KEY[k] = state
        _save_state(k, state)
        return True, dict(state)


def start_job(job_type="batch_clipping", total_clips=10, source_title="Video", user_id=None):
    with _LOCK:
        k = _key(user_id)
        now = time.time()
        initial_remaining = max(1, total_clips) * 32
        eta_dt = datetime.now() + timedelta(seconds=initial_remaining)
        state = {
            "is_running": True,
            "job_id": f"job_{k}_{int(now)}",
            "job_type": job_type,
            "source_title": source_title,
            "total_clips": max(1, total_clips),
            "current_clip": 1,
            "stage": "downloading",
            "stage_label": f"Preparing {total_clips} clip(s)...",
            "sub_step": "Downloading & analyzing video stream",
            "progress_pct": 4,
            "start_time": now,
            "elapsed_seconds": 0,
            "estimated_remaining_seconds": initial_remaining,
            "eta_display": format_duration(initial_remaining),
            "eta_clock": eta_dt.strftime("%I:%M %p"),
            "completed_clips": [],
            "error": None,
        }
        _JOBS_BY_KEY[k] = state
        _save_state(k, state)
        return dict(state)


def update_progress(clip_num=None, stage="processing", stage_label=None, sub_step="", sub_progress=0.0, user_id=None):
    with _LOCK:
        k = _key(user_id)
        state = _load_state(k)
        if not state.get("is_running"):
            return

        if clip_num is None:
            clip_num = state.get("current_clip", 1)

        now = time.time()
        start = state.get("start_time") or now
        elapsed = max(1.0, now - start)
        total = max(1, state.get("total_clips", 1))
        clip_progress = (clip_num - 1) + max(0.0, min(0.99, sub_progress))
        pct = int(min(98, max(4, (clip_progress / total) * 100)))

        if clip_progress >= 0.4:
            rate_per_clip = elapsed / clip_progress
            remaining_sec = int(max(0.0, total - clip_progress) * rate_per_clip)
        else:
            remaining_sec = max(5, int((total * 32) - elapsed))

        eta_dt = datetime.now() + timedelta(seconds=remaining_sec)
        state.update({
            "current_clip": clip_num,
            "stage": stage,
            "stage_label": stage_label or f"Processing clip {clip_num} of {total}...",
            "sub_step": sub_step,
            "progress_pct": pct,
            "elapsed_seconds": int(elapsed),
            "estimated_remaining_seconds": remaining_sec,
            "eta_display": format_duration(remaining_sec),
            "eta_clock": eta_dt.strftime("%I:%M %p"),
        })
        _save_state(k, state)


def add_completed_clip(clip_info, user_id=None):
    with _LOCK:
        k = _key(user_id)
        state = _load_state(k)
        if state.get("is_running"):
            state.setdefault("completed_clips", []).append(clip_info)
            _save_state(k, state)


def finish_job(success=True, error=None, user_id=None):
    with _LOCK:
        k = _key(user_id)
        state = _load_state(k)
        now = time.time()
        start = state.get("start_time") or now
        elapsed = int(now - start)
        state.update({
            "is_running": False,
            "stage": "complete" if success else "error",
            "stage_label": f"Completed {len(state.get('completed_clips', []))} clip(s)" if success else f"Error: {error}",
            "sub_step": "Ready" if success else str(error or "Failed"),
            "progress_pct": 100 if success else state.get("progress_pct", 0),
            "elapsed_seconds": elapsed,
            "estimated_remaining_seconds": 0,
            "eta_display": "00:00",
            "error": error,
        })
        _save_state(k, state)


def get_job_status(user_id=None):
    with _LOCK:
        k = _key(user_id)
        state = _load_state(k)
        if state.get("is_running") and state.get("start_time"):
            now = time.time()
            sf = _status_file(k)
            if sf.exists():
                try:
                    if now - sf.stat().st_mtime > 300:
                        state["is_running"] = False
                        state["stage"] = "idle"
                        state["error"] = "Job timed out"
                        _save_state(k, state)
                        return dict(state)
                except Exception:
                    pass
            elapsed = int(now - state["start_time"])
            state["elapsed_seconds"] = elapsed
            total = max(1, state.get("total_clips", 1))
            completed = len(state.get("completed_clips", []))
            state["current_clip"] = min(total, completed + 1)
            state["progress_pct"] = max(state.get("progress_pct", 4), int(min(98, ((completed + 0.35) / total) * 100)))
        return dict(state)
