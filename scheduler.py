"""
Apex / Prime Pulse - Algorithmic Peak-Time Scheduler
Calculates optimal viral traffic publishing slots (3 Shorts / Day at 12:00, 16:30, 20:30 IST).
Formats timestamps for YouTube Data API v3 `publishAt` (RFC 3339 UTC).
"""

import json
import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# IST timezone (+5:30)
IST_TZ = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
DEFAULT_SLOTS = ["12:00", "16:30", "20:30"]

def load_config():
    config_path = BASE_DIR / "config.json"
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def get_next_publishing_slots(count=10):
    """
    Generates the next `count` optimal publishing slots (3 per day).
    Returns list of slot dicts with:
      - ist_display: e.g. "Today, 04:30 PM IST"
      - utc_rfc3339: e.g. "2026-11-30T11:00:00.000Z"
    """
    config = load_config()
    slot_times = config.get("schedule_slots_ist", DEFAULT_SLOTS)

    # Current IST time
    now_ist = datetime.datetime.now(IST_TZ)

    slots = []
    current_day = now_ist.date()
    buffer_minutes = datetime.timedelta(minutes=30)

    while len(slots) < count:
        for slot_str in slot_times:
            hour, minute = map(int, slot_str.split(":"))
            slot_ist_dt = datetime.datetime(
                year=current_day.year,
                month=current_day.month,
                day=current_day.day,
                hour=hour,
                minute=minute,
                second=0,
                tzinfo=IST_TZ
            )

            # Check if this slot is at least 30 min in the future
            if slot_ist_dt > now_ist + buffer_minutes:
                # Convert to UTC for YouTube API
                slot_utc_dt = slot_ist_dt.astimezone(datetime.timezone.utc)

                # Display string
                day_diff = (slot_ist_dt.date() - now_ist.date()).days
                if day_diff == 0:
                    day_label = "Today"
                elif day_diff == 1:
                    day_label = "Tomorrow"
                else:
                    day_label = slot_ist_dt.strftime("%A (%b %d)")

                time_label = slot_ist_dt.strftime("%I:%M %p")
                ist_display = f"{day_label} @ {time_label} IST"
                utc_rfc3339 = slot_utc_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")

                slots.append({
                    "slot_index": len(slots) + 1,
                    "ist_display": ist_display,
                    "utc_rfc3339": utc_rfc3339,
                    "date_ist": str(slot_ist_dt.date()),
                    "time_ist": time_label
                })

                if len(slots) >= count:
                    break

        current_day += datetime.timedelta(days=1)

    return slots

if __name__ == "__main__":
    print("[TEST] Calculating next 10 peak-hour slots (3 shorts/day):")
    slots = get_next_publishing_slots(10)
    for s in slots:
        print(f"  Clip #{s['slot_index']:02d}: {s['ist_display']}  -->  {s['utc_rfc3339']}")
