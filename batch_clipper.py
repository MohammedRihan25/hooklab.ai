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
from concurrent.futures import ThreadPoolExecutor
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
import job_tracker
import algorithm_brain
import channel_profiles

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

def select_clip_start_times(info, total_duration, clip_duration, num_clips):
    """
    Picks the best non-overlapping start seconds for `num_clips`.
    Prioritizes YouTube retention heatmap ("Most Replayed") spikes when available,
    then fills remaining slots uniformly across usable duration.
    """
    total_duration = max(clip_duration + 10, int(total_duration or 1200))
    if total_duration <= 180:
        usable_start = min(10, max(0, total_duration // 10))
        usable_end = max(usable_start + clip_duration, total_duration - 5)
    else:
        usable_start = 45
        usable_end = max(usable_start + clip_duration, total_duration - 30)

    max_start = max(usable_start, total_duration - clip_duration - 2)
    min_gap = clip_duration + 8
    chosen = []

    heatmap = info.get("heatmap") or []
    if heatmap:
        ranked = sorted(
            [b for b in heatmap if isinstance(b, dict) and b.get("value", 0) > 0],
            key=lambda b: b.get("value", 0),
            reverse=True,
        )
        for bucket in ranked:
            if len(chosen) >= num_clips:
                break
            peak_start = int(max(usable_start, min(max_start, bucket.get("start_time", 0) - 3)))
            if all(abs(peak_start - existing) >= min_gap for existing in chosen):
                chosen.append(peak_start)
        if chosen:
            print(f"[BATCH] 🎯 Heatmap AI selected {len(chosen)}/{num_clips} Most-Replayed peaks: {sorted(chosen)}")

    # Fill any remaining slots uniformly without overlapping existing peaks
    if len(chosen) < num_clips:
        usable_range = max(1, max_start - usable_start)
        step = max(15, int(usable_range / max(1, num_clips)))
        for idx in range(num_clips * 2):
            if len(chosen) >= num_clips:
                break
            cand = min(max_start, usable_start + (idx * max(15, step // 2)))
            if all(abs(cand - existing) >= min_gap for existing in chosen):
                chosen.append(int(cand))

    # Final fallback if video is short and slots must overlap slightly
    while len(chosen) < num_clips:
        fallback_idx = len(chosen)
        step = max(10, (max_start - usable_start) // max(1, num_clips))
        chosen.append(int(min(max_start, usable_start + fallback_idx * step)))

    return sorted(chosen[:num_clips])


def select_topic_moments(source_path: str, topic_prompt: str, clip_duration: int, num_clips: int, language: str = None) -> list[int]:
    """
    'Clip Anything' Topic-Focused Slicer:
    Transcribes segments of `source_path` with Faster-Whisper, matches topic keywords,
    and snaps clip start times cleanly to sentence/segment boundaries.
    """
    import re
    import subprocess
    import numpy as np
    import subtitles_engine

    topic_words = set(re.findall(r"\w+", (topic_prompt or "").lower(), flags=re.UNICODE))
    topic_words = {w for w in topic_words if len(w) >= 2}
    if not topic_words:
        return []

    try:
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(source_path), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"]
        res = subprocess.run(cmd, capture_output=True, check=True, timeout=45)
        audio = np.frombuffer(res.stdout, np.int16).flatten().astype(np.float32) / 32768.0
        if len(audio) < 16000 * 5:
            return []

        model = subtitles_engine.get_whisper_model()
        lang_arg = None if (not language or str(language).lower() == "auto") else str(language).lower()
        segments, _ = model.transcribe(audio, language=lang_arg, beam_size=1, vad_filter=True)
        seg_list = list(segments)
        if not seg_list:
            return []

        chosen = []
        min_gap = max(12, clip_duration + 4)
        max_sec = max(0, int(seg_list[-1].end))

        # Semantic AI matching via free LLM router when available
        try:
            import llm_router
            if llm_router.has_available_provider():
                transcript_lines = "\n".join(
                    f"[{int(s.start)}s] {s.text.strip()}"
                    for s in seg_list[:140]
                    if s.text and s.text.strip()
                )
                ai_res = llm_router.chat_json(
                    "You select the best non-overlapping clip start timestamps (integer seconds) from a video transcript matching the user's topic request. Return JSON: {\"start_seconds\": [int, ...]}.",
                    f"Topic request: {topic_prompt}\nTarget clip duration: {clip_duration}s\nPick up to {num_clips} start seconds (spaced >= {min_gap}s apart).\nTranscript:\n{transcript_lines[:4500]}",
                    temperature=0.2,
                    max_tokens=200,
                    timeout=10.0,
                    task="long",
                )
                if isinstance(ai_res, dict) and isinstance(ai_res.get("start_seconds"), list):
                    for raw_s in ai_res["start_seconds"]:
                        if len(chosen) >= num_clips:
                            break
                        try:
                            sec = max(0, min(max_sec, int(round(float(raw_s)))))
                            if all(abs(sec - ex) >= min_gap for ex in chosen):
                                chosen.append(sec)
                        except (TypeError, ValueError):
                            continue
                    if chosen:
                        print(f"[BATCH] 🧠 Semantic AI selected {len(chosen)} moments for '{topic_prompt}': {sorted(chosen)}")
        except Exception as ai_e:
            print(f"[BATCH] Semantic AI topic fallback ({ai_e})")

        scored = []
        for idx, seg in enumerate(seg_list):
            window_text = " ".join(
                s.text for s in seg_list[idx:] if s.start <= seg.start + clip_duration
            ).lower()
            win_tokens = set(re.findall(r"\w+", window_text, flags=re.UNICODE))
            hits = len(topic_words & win_tokens)
            # Partial substring match for morphological languages (Hindi/Spanish/etc.)
            if hits == 0:
                hits = sum(1 for tw in topic_words if tw in window_text)
            if hits > 0:
                scored.append((hits, max(0, int(seg.start))))

        scored.sort(key=lambda x: x[0], reverse=True)
        for _, sec in scored:
            if len(chosen) >= num_clips:
                break
            if all(abs(sec - ex) >= min_gap for ex in chosen):
                chosen.append(sec)
        if chosen:
            print(f"[BATCH] 🎯 Clip-Anything matched {len(chosen)} topic moments for '{topic_prompt}': {sorted(chosen)}")
        return sorted(chosen)
    except Exception as e:
        print(f"[BATCH] Topic matching fallback ({e})")
        return []


def run_batch_clipping(
    url,
    num_clips=10,
    clip_duration=None,
    auto_publish=False,
    channel_id=None,
    edit_style=None,
    layout="auto",
    caption_preset=None,
    language=None,
    caption_task="transcribe",
    user_id=None,
    topic_prompt=None,
    aspect_ratio="9:16",
    brand_watermark=None,
    brand_color=None,
):
    """
    Slices `num_clips` from `url`, applies channel-specific Kivro Football or Speed Edit style,
    enforces quality gates, schedules 3/day at peak IST times, and notifies via Telegram/WhatsApp.
    """
    recipe = algorithm_brain.get_optimal_recipe()
    if clip_duration is None:
        clip_duration = recipe.get("ideal_clip_duration", 28)

    info = clipper.get_video_info(url)
    source_title = info.get("title", "Viral Stream")
    total_duration = info.get("duration", 1200) or 1200

    import config_loader
    cfg = config_loader.load_config()
    saas_mode = cfg.get("saas_mode", True)
    active_cid = channel_id or channel_profiles.infer_channel_from_source(source_title, url, saas_mode=saas_mode)
    profile = channel_profiles.get_profile(active_cid)
    if saas_mode:
        active_style = edit_style or "speed_edits"
    else:
        active_style = edit_style or profile["edit_style"]

    print(f"\n=======================================================")
    print(f"🎬 BATCH CLIPPER [{profile['label']} | {active_style}]: {num_clips} Shorts")
    print(f"   Source URL: {url}")
    print(f"   🧠 Algo Brain Gen: {recipe.get('generation')} | Target Duration: {clip_duration}s")
    print(f"=======================================================\n")

    print(f"[BATCH] Source Video: {source_title}")
    print(f"[BATCH] Total Duration: {total_duration}s ({total_duration//60} mins)")

    # Calculate optimal scheduling slots (3 Shorts / day at 12:00, 16:30, 20:30 IST)
    slots = scheduler.get_next_publishing_slots(count=num_clips, channel_id=active_cid, user_id=user_id)
    if not slots:
        slots = [{"slot_index": i + 1, "ist_display": "Next Available Slot", "utc_rfc3339": None} for i in range(num_clips)]
    first_slot_str = slots[0]["ist_display"]
    last_slot_str = slots[-1]["ist_display"]
    schedule_summary = f"{first_slot_str}  to  {last_slot_str}"

    # Start or update live job timer and tracker
    if not job_tracker.get_job_status(user_id=user_id).get("is_running"):
        job_tracker.start_job(
            job_type="batch_clipping",
            total_clips=num_clips,
            source_title=source_title,
            user_id=user_id,
        )
    else:
        job_tracker.update_progress(
            clip_num=1,
            stage="downloading",
            stage_label=f"Preparing {num_clips} clip(s) from {source_title[:40]}...",
            sub_step="Downloading & analyzing video stream",
            sub_progress=0.08,
            user_id=user_id,
        )

    staged_results = []
    batch_ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    cfg = clipper.load_config()

    # For <=10 min videos, downloading once + local slicing avoids broken HLS section downloads and is 3-5x faster
    local_source_path = None
    if url and os.path.exists(str(url)):
        local_source_path = str(url)
    elif 0 < total_duration <= 600:
        batch_source_file = clipper.OUTPUT_DIR / f"batch_source_{batch_ts}.mp4"
        try:
            print(f"[BATCH] ⚡ Short/medium video ({total_duration}s <= 600s): Downloading single source once for fast local slicing...")
            local_source_path = clipper.download_full_source(url, batch_source_file)
        except Exception as dl_err:
            print(f"[BATCH] Single-source download fallback ({dl_err}), using per-slice prefetch...")
            local_source_path = None

    # Kivro Multi-Cut Football Montage Mode when we have local_source_path & >=90s duration
    use_kivro_montage = bool(local_source_path and active_style == "kivro_football" and total_duration >= 90)
    if use_kivro_montage:
        cuts_per_short = 4
        cut_len = 6.0
        usable_dur = max(25, total_duration - 20)
        max_by_duration = max(1, int(usable_dur // 32))
        target_clips = min(num_clips, 3, max_by_duration)
        all_peaks = clipper.find_distinct_audio_peaks(
            local_source_path,
            count=target_clips * cuts_per_short,
            cut_len=cut_len,
            exclude_head=8,
            exclude_tail=12,
            heatmap=info.get("heatmap"),
        )
        # Group strictly non-overlapping peaks without ever repeating a timestamp
        if len(all_peaks) >= cuts_per_short:
            effective_clips = max(1, min(target_clips, len(all_peaks) // cuts_per_short))
            peak_groups = [
                all_peaks[i * cuts_per_short : (i + 1) * cuts_per_short]
                for i in range(effective_clips)
            ]
        else:
            effective_clips = 1
            peak_groups = [all_peaks[:cuts_per_short]]

        clip_work_dirs = [clipper.OUTPUT_DIR / f"clip_{batch_ts}_{i + 1}" for i in range(effective_clips)]
        start_time_strs = [clipper.format_time(grp[0]) for grp in peak_groups]
        num_clips = effective_clips
        print(f"[BATCH] 🎯 Selected {num_clips} unique montage Short(s) from distinct peaks: {peak_groups}")
    else:
        if local_source_path:
            usable_dur = max(clip_duration + 10, total_duration - 16)
            max_by_dur = max(1, int(usable_dur // max(20, clip_duration)))
            num_clips = min(num_clips, max_by_dur)
            start_seconds_list = []
            if topic_prompt and str(topic_prompt).strip():
                start_seconds_list = select_topic_moments(local_source_path, topic_prompt, clip_duration, num_clips, language=language)
            if len(start_seconds_list) < num_clips:
                audio_peaks = clipper.find_distinct_audio_peaks(
                    local_source_path,
                    count=num_clips,
                    cut_len=clip_duration,
                    exclude_head=6,
                    exclude_tail=10,
                    heatmap=info.get("heatmap"),
                )
                for sec in audio_peaks:
                    if len(start_seconds_list) >= num_clips:
                        break
                    if all(abs(sec - ex) >= clip_duration + 4 for ex in start_seconds_list):
                        start_seconds_list.append(sec)
            num_clips = max(1, len(start_seconds_list))
        else:
            start_seconds_list = select_clip_start_times(info, total_duration, clip_duration, num_clips)
        clip_work_dirs = [clipper.OUTPUT_DIR / f"clip_{batch_ts}_{i + 1}" for i in range(num_clips)]
        start_time_strs = [clipper.format_time(sec) for sec in start_seconds_list]

    download_pool = ThreadPoolExecutor(max_workers=2)
    download_futures = []
    if not use_kivro_montage:
        for i in range(num_clips):
            if local_source_path:
                download_futures.append(
                    download_pool.submit(
                        clipper.slice_local_source,
                        local_source_path,
                        start_time_strs[i],
                        clip_duration,
                        clip_work_dirs[i],
                        cfg,
                        True,
                    )
                )
            else:
                download_futures.append(
                    download_pool.submit(
                        clipper.download_raw_slice,
                        url,
                        start_time_strs[i],
                        clip_duration,
                        clip_work_dirs[i],
                        cfg,
                    )
                )

    try:
        for i in range(num_clips):
            clip_num = i + 1
            slot = slots[i] if i < len(slots) else slots[-1]
            start_time_str = start_time_strs[i]
            work_dir = clip_work_dirs[i]

            print(f"\n--- [CLIP {clip_num}/{num_clips}] Style={active_style} at {start_time_str} (Scheduled: {slot['ist_display']}) ---")
            job_tracker.update_progress(
                clip_num=clip_num,
                stage="downloading",
                stage_label=f"Clip {clip_num}/{num_clips}: Preparing {profile['short_label']} moment...",
                sub_step="Slicing peak highlight moments",
                sub_progress=0.15,
                user_id=user_id,
            )

            try:
                if use_kivro_montage:
                    group_peaks = peak_groups[i]
                    montage_paths = []
                    for c_idx, pk in enumerate(group_peaks):
                        sub_dir = work_dir / f"cut_{c_idx}"
                        montage_paths.append(
                            clipper.slice_local_source(
                                local_source_path,
                                int(pk),
                                int(cut_len),
                                work_dir=sub_dir,
                                cfg=cfg,
                                skip_hype_seek=True,
                            )
                        )
                    staged_clip = clipper.download_and_clip(
                        url=url,
                        start_time=start_time_str,
                        duration=int(len(montage_paths) * cut_len),
                        layout=layout,
                        clip_index=clip_num,
                        video_info=info,
                        work_dir=work_dir,
                        channel_id=active_cid,
                        edit_style=active_style,
                        montage_slice_paths=montage_paths,
                        caption_preset=caption_preset,
                        language=language,
                        caption_task=caption_task,
                        user_id=user_id,
                        aspect_ratio=aspect_ratio,
                        brand_watermark=brand_watermark,
                        brand_color=brand_color,
                    )
                else:
                    pre_raw_path = download_futures[i].result()
                    staged_clip = clipper.download_and_clip(
                        url=url,
                        start_time=start_time_str,
                        duration=clip_duration,
                        layout=layout,
                        clip_index=clip_num,
                        video_info=info,
                        pre_downloaded_raw_path=pre_raw_path,
                        work_dir=work_dir,
                        channel_id=active_cid,
                        edit_style=active_style,
                        enforce_quality_gate=True,
                        caption_preset=caption_preset,
                        language=language,
                        caption_task=caption_task,
                        user_id=user_id,
                        aspect_ratio=aspect_ratio,
                        brand_watermark=brand_watermark,
                        brand_color=brand_color,
                    )

                # Generate authentic human copy grounded in the clip's transcribed speech
                import human_copywriter
                copy_handle = (brand_watermark or cfg.get("brand_watermark") or cfg.get("watermark_text", "HOOKLAB")) if cfg.get("saas_mode", True) else profile["watermark_text"]
                copy_pkg = human_copywriter.generate_human_social_package(
                    source_title,
                    clip_num,
                    num_clips,
                    transcript=staged_clip.get("transcript", ""),
                    channel_handle=copy_handle,
                )
                active_title = copy_pkg["selected_title"]

                uploader.update_staged_video(staged_clip["id"], {
                    "title": active_title,
                    "title_alternatives": copy_pkg["titles"],
                    "description": copy_pkg["yt_description"],
                    "instagram_caption": copy_pkg["ig_caption"],
                    "pinned_comment": copy_pkg["pinned_comment"],
                    "first_comment": copy_pkg["pinned_comment"],
                    "hook_banner": copy_pkg["hook_banner"],
                    "tags": copy_pkg["tags"],
                    "category_id": copy_pkg.get("category_id", "17" if active_cid == "football" else "24"),
                    "publish_at": slot["utc_rfc3339"],
                    "scheduled_display": slot["ist_display"],
                    "scheduled_slot_index": slot["slot_index"],
                    "instagram_status": "scheduled" if auto_publish else "pending_approval",
                    "instagram_publish_at": slot["utc_rfc3339"],
                    "instagram_scheduled_display": slot["ist_display"],
                    "channel_profile": active_cid,
                    "edit_style": active_style,
                    "algo_dna": {
                        "hook_type": recipe.get("recommended_hook_type", "shock_disbelief"),
                        "broll_type": "none",
                        "duration": clip_duration,
                        "subtitle_style": "none" if active_style == "kivro_football" else "neon_kinetic",
                        "generation": recipe.get("generation", 1)
                    }
                }, channel_id=active_cid, user_id=user_id)

                # Record DNA in Algorithm Brain for future post-upload learning
                try:
                    algorithm_brain.record_video_dna(staged_clip["id"], {
                        "hook_type": recipe.get("recommended_hook_type", "shock_disbelief"),
                        "broll_type": "none",
                        "duration": clip_duration,
                        "subtitle_style": "none" if active_style == "kivro_football" else "neon_kinetic"
                    })
                except Exception as d_err:
                    print(f"[DNA ERROR] {d_err}")

                staged_results.append(staged_clip)
                job_tracker.add_completed_clip({
                    "id": staged_clip["id"],
                    "title": active_title,
                    "clip_num": clip_num,
                    "slot": slot["ist_display"]
                }, user_id=user_id)
                job_tracker.update_progress(
                    clip_num=clip_num,
                    stage="staging",
                    stage_label=f"Clip {clip_num}/{num_clips} staged successfully!",
                    sub_step=f"Queued for {slot['ist_display']}",
                    sub_progress=1.0,
                    user_id=user_id,
                )
                print(f"[CLIP {clip_num}] Successfully staged with scheduled slot: {slot['ist_display']}")

                # Dispatch 2-way interactive Telegram action card (personal mode only)
                import config_loader
                if clip_num == 1 and not config_loader.load_config().get("saas_mode", True):
                    try:
                        import telegram_bot_daemon
                        telegram_bot_daemon.send_staged_card(staged_clip["id"])
                    except Exception as tge:
                        print(f"[TELEGRAM CARD NOTICE] {tge}")

                # If auto_publish is enabled, push directly to YouTube as Scheduled
                if auto_publish:
                    uploader.publish_to_youtube(staged_clip["id"], channel_id=active_cid, user_id=user_id)
                    print(f"[CLIP {clip_num}] Uploaded to YouTube Scheduled release!")

            except Exception as e:
                print(f"[CLIP {clip_num} ERROR] Failed: {e}")
                clipper.cleanup_temp_work_dir(work_dir)
    finally:
        download_pool.shutdown(wait=False)
        if local_source_path and local_source_path != str(url) and os.path.exists(local_source_path):
            try:
                Path(local_source_path).unlink(missing_ok=True)
            except Exception:
                pass

    if staged_results:
        job_tracker.finish_job(success=True, user_id=user_id)
    else:
        job_tracker.finish_job(success=False, error="No clips could be generated from this video.", user_id=user_id)

    import config_loader
    if not config_loader.load_config().get("saas_mode", True):
        # Step 4: Transmit Mobile Push Alerts (personal mode only)
        whatsapp_notifier.notify_batch_completed(
            source_title=source_title,
            clip_count=len(staged_results),
            schedule_range_str=schedule_summary
        )

        # Telegram Instant Push Alert with First Short Thumbnail
        try:
            sample_thumb = None
            if staged_results and staged_results[0].get("dir_path"):
                cand_thumb = Path(staged_results[0]["dir_path"]) / "thumbnail.jpg"
                if cand_thumb.exists():
                    sample_thumb = str(cand_thumb)

            tg_msg = (
                f"🎬 <b>NEW BATCH READY: {len(staged_results)} VIRAL SHORTS!</b>\n\n"
                f"📌 <b>Source:</b> {source_title}\n"
                f"📅 <b>Schedule:</b> 3 Shorts/Day ({schedule_summary})\n"
                f"🔗 <b>Review & Launch:</b> http://localhost:5050\n"
            )
            telegram_notifier.send_telegram(tg_msg, photo_path=sample_thumb)
            print("[TELEGRAM] Batch completion notification sent!")
        except Exception as e:
            print(f"[TELEGRAM ERROR] {e}")

    print("\n" + "=" * 65)
    print(f"BATCH COMPLETE: {len(staged_results)} Shorts created!")
    print(f"   Dashboard Queue : http://localhost:5050")
    print("=" * 65 + "\n")

    return staged_results

if __name__ == "__main__":
    test_url = sys.argv[1] if len(sys.argv) > 1 else "https://youtu.be/PHSsdHu2Er0"
    num = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    run_batch_clipping(test_url, num_clips=num)
