"""
Apex / Prime Pulse - Batch 10+ Multi-Clip Slicer Engine
Ingests one long-form video (Speed, Ronaldo, MrBeast), slices 10+ distinct 30-40s clips,
reframes each to 9:16 vertical Short, assigns optimal algorithmic publishing slots (3/day),
and sends direct WhatsApp notifications to +91 8317487020.
"""

import os
import sys
import json
import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output" / "batch_clips"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(BASE_DIR))
import clipper
import scheduler
import uploader
import whatsapp_notifier
import telegram_notifier

def generate_clip_titles(source_title, clip_idx, total_clips):
    """Generates distinct click-tested title variations per clip."""
    lower = source_title.lower()
    if "speed" in lower or "ishowspeed" in lower:
        variants = [
            f"Speed Did NOT Expect This To Happen 💀 (Part {clip_idx})",
            f"IShowSpeed Went Absolutely Insane Here 😭 [Part {clip_idx}]",
            f"Speed Lost His Mind Right Here ⚡ (Clip {clip_idx})",
            f"Nobody Expected Speed To Do This 🚨 [Part {clip_idx}]"
        ]
        tags = ["IShowSpeed", "Speed", "SpeedLive", "Shorts", "Trending", "KaiCenat", "Ronaldo"]
    elif "ronaldo" in lower or "cr7" in lower:
        variants = [
            f"Ronaldo Had The Entire Stadium Shook 🐐 (Part {clip_idx})",
            f"Cristiano Ronaldo Proved Everyone Wrong 👑 [Part {clip_idx}]",
            f"Why Everyone Respects Ronaldo ⚡ (Clip {clip_idx})",
            f"Ronaldo's Coldest Moment Ever 🥶 [Part {clip_idx}]"
        ]
        tags = ["Ronaldo", "CR7", "CristianoRonaldo", "Football", "Shorts", "GOAT", "AlNassr"]
    elif "mrbeast" in lower or "beast" in lower:
        variants = [
            f"MrBeast Gave Away $100,000 Right Here 🤯 (Part {clip_idx})",
            f"The Craziest Thing In MrBeast's Video 💰 [Part {clip_idx}]",
            f"MrBeast Couldn't Believe This Happened 🚨 (Clip {clip_idx})",
            f"What MrBeast Actually Spent On This 💸 [Part {clip_idx}]"
        ]
        tags = ["MrBeast", "Beast", "Feastables", "Shorts", "Challenge", "Trending", "Viral"]
    else:
        variants = [
            f"{source_title[:42]} 💀 (Part {clip_idx})",
            f"Wait Until The End... (UNBELIEVABLE) 😱 [Part {clip_idx}]",
            f"The Craziest Part Of This Entire Video 🚨 (Part {clip_idx})",
            f"Nobody Expected This ⚡ [Part {clip_idx}]"
        ]
        tags = ["Shorts", "Viral", "Trending", "Moments", "Clips"]
    return variants, tags

def run_batch_clipping(url, num_clips=10, clip_duration=35, auto_publish=False):
    """
    Slices `num_clips` (default 10) from `url`, schedules them 3/day at peak IST times,
    and alerts the user via WhatsApp on +91 8317487020.
    """
    print(f"\n=======================================================")
    print(f"🎬 BATCH CLIPPER: Generating {num_clips} Shorts from 1 Video")
    print(f"   Source URL: {url}")
    print(f"=======================================================\n")

    info = clipper.get_video_info(url)
    source_title = info.get("title", "Viral Stream")
    total_duration = info.get("duration", 1200)

    print(f"[BATCH] Source Video: {source_title}")
    print(f"[BATCH] Total Duration: {total_duration}s ({total_duration//60} mins)")

    # Avoid intro (first 60s) and outro (last 60s)
    usable_start = 60
    usable_end = max(usable_start + 120, total_duration - 60)
    usable_range = usable_end - usable_start

    step_seconds = max(30, int(usable_range / num_clips))

    # Calculate optimal scheduling slots (3 Shorts / day at 12:00, 16:30, 20:30 IST)
    slots = scheduler.get_next_publishing_slots(count=num_clips)
    first_slot_str = slots[0]["ist_display"]
    last_slot_str = slots[-1]["ist_display"]
    schedule_summary = f"{first_slot_str}  to  {last_slot_str}"

    staged_results = []

    for i in range(num_clips):
        clip_num = i + 1
        slot = slots[i]
        start_sec = usable_start + (i * step_seconds)
        start_time_str = clipper.format_time(start_sec)

        print(f"\n--- [CLIP {clip_num}/{num_clips}] Slicing at {start_time_str} (Scheduled: {slot['ist_display']}) ---")

        try:
            # Slices and reframes 9:16
            staged_clip = clipper.download_and_clip(
                url=url,
                start_time=start_time_str,
                duration=clip_duration,
                layout="blur_stack"
            )

            # Update titles and schedule slot
            titles, tags = generate_clip_titles(source_title, clip_num, num_clips)
            uploader.update_staged_video(staged_clip["id"], {
                "title": titles[0],
                "title_alternatives": titles,
                "tags": tags,
                "publish_at": slot["utc_rfc3339"],
                "scheduled_display": slot["ist_display"],
                "scheduled_slot_index": slot["slot_index"]
            })

            staged_results.append(staged_clip)
            print(f"[CLIP {clip_num}] Successfully staged with scheduled slot: {slot['ist_display']}")

            # Dispatch 2-way interactive Telegram action card
            if clip_num == 1:
                try:
                    import telegram_bot_daemon
                    telegram_bot_daemon.send_staged_card(staged_clip["id"])
                except Exception as tge:
                    print(f"[TELEGRAM CARD NOTICE] {tge}")

            # If auto_publish is enabled, push directly to YouTube as Scheduled
            if auto_publish:
                uploader.publish_to_youtube(staged_clip["id"])
                print(f"[CLIP {clip_num}] Uploaded to YouTube Scheduled release!")

        except Exception as e:
            print(f"[CLIP {clip_num} ERROR] Failed: {e}")

    # Step 4: Transmit Mobile Push Alerts
    whatsapp_notifier.notify_batch_completed(
        source_title=source_title,
        clip_count=len(staged_results),
        schedule_range_str=schedule_summary
    )

    # Telegram Instant Push Alert with First Short Thumbnail
    try:
        sample_thumb = None
        if staged_results:
            first_dir = BASE_DIR / "staged" / staged_results[0]["id"]
            if (first_dir / "thumbnail.jpg").exists():
                sample_thumb = str(first_dir / "thumbnail.jpg")

        tg_msg = (
            f"🎬 <b>NEW BATCH READY: {len(staged_results)} VIRAL SHORTS!</b>\n\n"
            f"📌 <b>Source:</b> {source_title}\n"
            f"📅 <b>Schedule:</b> 3 Shorts/Day ({schedule_summary})\n"
            f"⚡ <b>Formatting:</b> 50/50 Split-Screen + Gold Kinetic Subtitles\n\n"
            f"🔗 <b>Review & 1-Click Launch:</b>\n"
            f"PC: http://localhost:5050\n"
            f"Mobile: http://192.168.1.11:5050"
        )
        telegram_notifier.send_telegram(tg_msg, photo_path=sample_thumb)
        print("[TELEGRAM] Batch completion notification sent!")
    except Exception as e:
        print(f"[TELEGRAM ERROR] {e}")

    print("\n" + "=" * 65)
    print(f"🎉 BATCH COMPLETE: {len(staged_results)} Shorts created & scheduled!")
    print(f"   Schedule window : {schedule_summary}")
    print(f"   Telegram Push   : Sent to @PrimePulseClipsbot")
    print(f"   Dashboard Queue : http://localhost:5050")
    print("=" * 65 + "\n")

    return staged_results

if __name__ == "__main__":
    test_url = sys.argv[1] if len(sys.argv) > 1 else "https://youtu.be/PHSsdHu2Er0"
    num = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    run_batch_clipping(test_url, num_clips=num)
