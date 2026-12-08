"""
Apex / Prime Pulse - Smart Queue-Aware & Calendar-Aware Scheduler
Guarantees strict algorithmic pacing across YouTube Shorts and Instagram Reels:
1. Queue & Calendar Awareness: Inspects existing staged & published queue; NEVER schedules duplicate slots.
2. Strict Daily Quota: Enforces max 3 Shorts/Reels per day (12:00, 16:30, 20:30 IST) to prevent algorithmic spam penalties.
3. Automatic Day Advancement: If today is full, automatically rolls to Tomorrow. If Tomorrow is full, advances to Day 3, 4, 5...
4. Auto-Rebalance Engine: Cleans up any existing duplicate schedules across the pipeline with 1 call.
"""

import os
import sys
import json
import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"

# IST timezone (+5:30)
IST_TZ = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
DEFAULT_SLOTS = ["12:00", "16:30", "20:30"]
DEFAULT_MAX_PER_DAY = 3

def load_config():
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def _format_utc_offset(offset_mins: int) -> str:
    if offset_mins == 330:
        return "IST"
    if offset_mins == 0:
        return "UTC"
    sign = "+" if offset_mins >= 0 else "-"
    abs_m = abs(offset_mins)
    return f"UTC{sign}{abs_m // 60:02d}:{abs_m % 60:02d}"


def normalize_slot_times(raw_slots) -> list[str]:
    """Parses, validates, deduplicates, and sorts HH:MM slot strings."""
    if isinstance(raw_slots, str):
        raw_slots = [s.strip() for s in raw_slots.split(",") if s.strip()]
    valid = set()
    for item in (raw_slots or []):
        parts = str(item).strip().split(":")
        if len(parts) != 2:
            continue
        try:
            h, m = int(parts[0]), int(parts[1])
            if 0 <= h <= 23 and 0 <= m <= 59:
                valid.add(f"{h:02d}:{m:02d}")
        except (TypeError, ValueError):
            continue
    return sorted(valid) if valid else list(DEFAULT_SLOTS)


def get_user_schedule_settings(user_id=None) -> dict:
    """Returns effective schedule slots, shorts_per_day, and timezone for a user or global config."""
    merged = dict(load_config())
    if user_id is not None:
        try:
            import saas_db
            merged.update(saas_db.get_user_prefs(user_id))
        except Exception:
            pass
    try:
        offset_mins = max(-720, min(840, int(merged.get("timezone_offset_minutes", 330))))
    except (TypeError, ValueError):
        offset_mins = 330
    tz = datetime.timezone(datetime.timedelta(minutes=offset_mins))
    tz_label = (merged.get("timezone_label") or "").strip() or _format_utc_offset(offset_mins)
    slots = normalize_slot_times(merged.get("schedule_slots") or merged.get("schedule_slots_ist") or DEFAULT_SLOTS)
    try:
        max_per_day = max(1, min(10, int(merged.get("shorts_per_day", len(slots) or DEFAULT_MAX_PER_DAY))))
    except (TypeError, ValueError):
        max_per_day = DEFAULT_MAX_PER_DAY
    return {
        "schedule_slots": slots,
        "shorts_per_day": max_per_day,
        "timezone_offset_minutes": offset_mins,
        "timezone_label": tz_label,
        "tz": tz,
    }


def format_display_in_tz(dt_utc: datetime.datetime, tz: datetime.timezone, tz_label: str) -> str:
    now_local = datetime.datetime.now(tz)
    dt_local = dt_utc.astimezone(tz)
    day_diff = (dt_local.date() - now_local.date()).days
    if day_diff == 0:
        day_label = "Today"
    elif day_diff == 1:
        day_label = "Tomorrow"
    else:
        day_label = dt_local.strftime("%a (%b %d)")
    time_label = dt_local.strftime("%I:%M %p")
    return f"{day_label} @ {time_label} {tz_label}"


def parse_iso_to_tz(ts_str, tz=IST_TZ):
    """Parses any RFC3339 / ISO timestamp string into timezone-aware datetime in `tz`."""
    if not ts_str:
        return None
    try:
        clean = ts_str.strip().replace("Z", "+00:00")
        dt = datetime.datetime.fromisoformat(clean)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt.astimezone(tz)
    except Exception:
        return None


def parse_iso_to_ist(ts_str):
    return parse_iso_to_tz(ts_str, IST_TZ)

def get_occupied_calendar(exclude_stage_ids=None, channel_id=None, user_id=None, tz=None):
    """
    Scans staged videos for `channel_id` / `user_id` to build a map of locked published & scheduled slots.
    """
    import uploader
    active_tz = tz or get_user_schedule_settings(user_id)["tz"]
    all_clips = uploader.list_staged_videos(channel_id=channel_id, user_id=user_id)
    exclude_stage_ids = set(exclude_stage_ids or [])
    
    occupied_slot_keys = set()
    date_counts = {}

    now_local = datetime.datetime.now(active_tz)

    for clip in all_clips:
        if clip.get("id") in exclude_stage_ids:
            continue
        
        status = clip.get("status", "")
        ig_status = clip.get("instagram_status", "")

        # Lock slots for published, approved, or already-scheduled clips
        is_locked = (
            status in ("approved", "published")
            or ig_status in ("scheduled", "published")
            or bool(clip.get("publish_at"))
        )
        if not is_locked:
            continue

        ts_candidates = [
            clip.get("publish_at"),
            clip.get("instagram_publish_at"),
            clip.get("published_at"),
            clip.get("instagram_published_at")
        ]

        for ts in ts_candidates:
            if not ts:
                continue
            dt_local = parse_iso_to_tz(ts, active_tz)
            if not dt_local:
                continue
            
            d_str = str(dt_local.date())
            slot_key = f"{d_str}_{dt_local.hour:02d}:{dt_local.minute:02d}"

            # If clip is in the future or was published today
            if dt_local.date() >= now_local.date():
                occupied_slot_keys.add(slot_key)
                date_counts[d_str] = date_counts.get(d_str, 0) + 1
                break  # Count once per clip

    return occupied_slot_keys, date_counts

def get_next_publishing_slots(count=10, ignore_occupied=False, exclude_stage_ids=None, channel_id=None, user_id=None):
    """
    Generates `count` collision-free, calendar-aware slots strictly respecting
    the user's custom posting times, timezone, and daily cap.
    """
    settings = get_user_schedule_settings(user_id)
    slot_times = settings["schedule_slots"]
    max_per_day = settings["shorts_per_day"]
    active_tz = settings["tz"]
    tz_label = settings["timezone_label"]

    now_local = datetime.datetime.now(active_tz)
    buffer_minutes = datetime.timedelta(minutes=15)

    occupied_keys, date_counts = (set(), {}) if ignore_occupied else get_occupied_calendar(
        exclude_stage_ids=exclude_stage_ids, channel_id=channel_id, user_id=user_id, tz=active_tz
    )

    slots = []
    current_day = now_local.date()

    # Safety loop limit (up to 60 days ahead)
    days_checked = 0
    while len(slots) < count and days_checked < 60:
        d_str = str(current_day)
        existing_for_day = date_counts.get(d_str, 0)

        # If day has already reached max quota, advance to next day immediately
        if existing_for_day >= max_per_day:
            current_day += datetime.timedelta(days=1)
            days_checked += 1
            continue

        for slot_str in slot_times:
            hour, minute = map(int, slot_str.split(":"))
            slot_local_dt = datetime.datetime(
                year=current_day.year,
                month=current_day.month,
                day=current_day.day,
                hour=hour,
                minute=minute,
                second=0,
                tzinfo=active_tz
            )

            slot_key = f"{d_str}_{hour:02d}:{minute:02d}"

            # Skip if slot is already occupied
            if slot_key in occupied_keys:
                continue

            # Check if slot is at least 15 minutes in the future
            if slot_local_dt > now_local + buffer_minutes:
                slot_utc_dt = slot_local_dt.astimezone(datetime.timezone.utc)
                time_label = slot_local_dt.strftime("%I:%M %p")
                ist_display = format_display_in_tz(slot_utc_dt, active_tz, tz_label)
                utc_rfc3339 = slot_utc_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")

                slot_dict = {
                    "slot_index": len(slots) + 1,
                    "ist_display": ist_display,
                    "utc_rfc3339": utc_rfc3339,
                    "date_ist": str(slot_local_dt.date()),
                    "time_ist": time_label
                }

                slots.append(slot_dict)
                occupied_keys.add(slot_key)
                date_counts[d_str] = date_counts.get(d_str, 0) + 1

                if len(slots) >= count or date_counts[d_str] >= max_per_day:
                    break

        current_day += datetime.timedelta(days=1)
        days_checked += 1

    return slots


def schedule_clip_custom(stage_id: str, target_utc_iso: str, user_id=None, channel_id=None, mark_ig_scheduled: bool = True) -> dict:
    """Assigns a user-chosen custom date/time (UTC ISO string) to a staged clip."""
    import uploader
    clean = (target_utc_iso or "").strip().replace("Z", "+00:00")
    dt = datetime.datetime.fromisoformat(clean)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    dt_utc = dt.astimezone(datetime.timezone.utc)
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    if dt_utc <= now_utc + datetime.timedelta(seconds=60):
        raise ValueError("Please pick a schedule time at least 1 minute in the future.")

    settings = get_user_schedule_settings(user_id)
    display_str = format_display_in_tz(dt_utc, settings["tz"], settings["timezone_label"])
    utc_rfc3339 = dt_utc.strftime("%Y-%m-%dT%H:%M:%S.000Z")

    updates = {
        "publish_at": utc_rfc3339,
        "scheduled_display": display_str,
        "instagram_publish_at": utc_rfc3339,
        "instagram_scheduled_display": display_str,
    }
    if mark_ig_scheduled:
        updates["instagram_status"] = "scheduled"
        updates["instagram_error"] = None

    updated = uploader.update_staged_video(stage_id, updates, channel_id=channel_id, user_id=user_id)
    if not updated:
        raise ValueError(f"Clip {stage_id} not found.")
    return updated

def rebalance_all_staged_schedules(channel_id=None, user_id=None):
    """
    Scans all pending/unreleased staged clips in the queue and reorganizes them
    into a clean, perfectly sequential, non-overlapping calendar (3 per day).
    Ensures identical synchronized timestamps for BOTH YouTube and Instagram!
    """
    import uploader
    clips = uploader.list_staged_videos(channel_id=channel_id, user_id=user_id)
    
    # Filter only unreleased clips (not published on either platform)
    unreleased = []
    for c in clips:
        st = c.get("status")
        ig_st = c.get("instagram_status")
        if st != "published" and ig_st != "published":
            unreleased.append(c)

    if not unreleased:
        return {"success": True, "rebalanced_count": 0, "message": "No unreleased clips to rebalance."}

    # Sort unreleased chronologically by creation timestamp to maintain narrative sequence
    unreleased.sort(key=lambda x: x.get("created_at") or "")

    # Generate fresh non-overlapping slots respecting already locked/published slots
    unreleased_ids = [c["id"] for c in unreleased]
    fresh_slots = get_next_publishing_slots(
        count=len(unreleased),
        ignore_occupied=False,
        exclude_stage_ids=unreleased_ids,
        channel_id=channel_id,
        user_id=user_id,
    )

    rebalanced_items = []
    for idx, clip in enumerate(unreleased):
        if idx >= len(fresh_slots):
            break
        slot = fresh_slots[idx]
        updates = {
            "publish_at": slot["utc_rfc3339"],
            "scheduled_display": slot["ist_display"],
            "scheduled_slot_index": slot["slot_index"],
            "instagram_publish_at": slot["utc_rfc3339"],
            "instagram_scheduled_display": slot["ist_display"],
            "instagram_status": "scheduled"
        }
        uploader.update_staged_video(clip["id"], updates, channel_id=channel_id, user_id=user_id)
        rebalanced_items.append({
            "id": clip["id"],
            "title": clip.get("title", ""),
            "new_slot": slot["ist_display"]
        })

    print(f"\n[SCHEDULER] 📅 Cleanly synchronized & scheduled {len(rebalanced_items)} staged clips across YouTube and Instagram!")
    return {
        "success": True,
        "rebalanced_count": len(rebalanced_items),
        "first_slot": fresh_slots[0]["ist_display"] if fresh_slots else "",
        "last_slot": fresh_slots[len(rebalanced_items) - 1]["ist_display"] if rebalanced_items else "",
        "items": rebalanced_items
    }

if __name__ == "__main__":
    print("Testing Smart Calendar-Aware Scheduler...")
    occ, cnts = get_occupied_calendar()
    print("Occupied slots:", len(occ))
    print("Counts per date:", json.dumps(cnts, indent=2))
    print("\nNext 10 Calendar-Aware Slots (Zero Overlaps):")
    slots = get_next_publishing_slots(10)
    for s in slots:
        print(f"  Slot #{s['slot_index']:02d}: {s['ist_display']}  [{s['utc_rfc3339']}]")
