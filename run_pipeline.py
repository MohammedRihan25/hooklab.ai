"""
Apex Visual Studio - Master Autonomous Pipeline Orchestrator
Connects Radar -> Script Engine -> Voice Engine -> Video Renderer -> Packager -> Safe Staging.
Guarantees human-in-the-loop: Every video is staged locally and awaits 1-click human approval.
"""

import os
import sys
import json
import argparse
import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

import radar
import script_engine
import voice_engine
import video_renderer
import packager
import uploader

def load_config():
    config_path = BASE_DIR / "config.json"
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "channel_name": "Apex Visual Studio",
        "default_voice": "en-US-ChristopherNeural",
        "approval_port": 5050
    }

def print_banner():
    banner = r"""
========================================================================
    ▲  A P E X   V I S U A L   S T U D I O  ▲
    Autonomous YouTube Factory & Human-in-the-Loop Staging Pipeline
========================================================================
"""
    print(banner)

def run_pipeline(topic_query=None, voice_name=None, launch_dashboard=False):
    print_banner()
    config = load_config()
    voice = voice_name or config.get("default_voice", "en-US-ChristopherNeural")
    
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = BASE_DIR / "output" / f"run_{timestamp}"
    run_dir.mkdir(parents=True, exist_ok=True)

    print(f"[*] Pipeline initialized at: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"[*] Workspace run directory: {run_dir}")

    # ==========================================
    # STEP 1: Radar Scan & Topic Selection
    # ==========================================
    print("\n[STEP 1/6] Scanning outlier topics and high-CPM demand signals...")
    if topic_query:
        # Custom topic query provided
        topic_blueprint = {
            "id": topic_query.lower().replace(" ", "_")[:24],
            "title_concept": topic_query,
            "core_premise": f"Comprehensive data breakdown of {topic_query}.",
            "curiosity_hook": f"The hidden mechanism behind {topic_query} that nobody talks about."
        }
    else:
        topic_blueprint = radar.scan_outliers()

    print(f"[*] Topic selected: {topic_blueprint.get('title_concept')}")
    print(f"[*] Curiosity hook: {topic_blueprint.get('curiosity_hook')}")

    # ==========================================
    # STEP 2: Retention Script Generation
    # ==========================================
    print("\n[STEP 2/6] Generating retention script (21-Formula Hook Architecture)...")
    script_data = script_engine.generate_script(topic_blueprint, format_type="short")
    print(f"[*] Generated {len(script_data.get('lines', []))} retention beats.")

    # ==========================================
    # STEP 3: Neural Voice Synthesis (Zero Cost)
    # ==========================================
    print(f"\n[STEP 3/6] Synthesizing neural speech with {voice}...")
    audio_dir = run_dir / "voice"
    audio_dir.mkdir(parents=True, exist_ok=True)
    timing_manifest, narration_path = voice_engine.generate_voiceover(
        script_data, str(audio_dir), voice=voice
    )
    print(f"[*] Audio synthesized: {narration_path}")
    print(f"[*] Total duration: {timing_manifest.get('total_duration')}s")

    # ==========================================
    # STEP 4: Cinematic Video Rendering
    # ==========================================
    print("\n[STEP 4/6] Rendering 1080x1920 vertical cinematic Short with kinetic typography...")
    output_mp4_path = str(run_dir / "rendered_short.mp4")
    render_temp_dir = str(run_dir / "render_cache")
    
    video_renderer.render_video(
        timing_manifest=timing_manifest,
        narration_audio_path=narration_path,
        output_mp4_path=output_mp4_path,
        temp_dir=render_temp_dir
    )
    print(f"[*] Video rendered: {output_mp4_path}")

    # ==========================================
    # STEP 5: High-CTR Packaging & Thumbnail Engine
    # ==========================================
    print("\n[STEP 5/6] Generating packaging, click-tested titles, and thumbnail...")
    package_manifest = packager.generate_packaging(
        topic_blueprint=topic_blueprint,
        script_data=timing_manifest,
        output_dir=str(run_dir)
    )
    print(f"[*] Primary Title: {package_manifest.get('title')}")
    print(f"[*] Thumbnail: {package_manifest.get('thumbnail_path')}")

    # ==========================================
    # STEP 6: Safe Staging (Human-in-the-Loop Gateway)
    # ==========================================
    print("\n[STEP 6/6] Depositing production bundle into Safe Staging Queue...")
    staged_data = uploader.stage_video(
        video_path=output_mp4_path,
        thumbnail_path=package_manifest.get("thumbnail_path"),
        package_manifest=package_manifest,
        topic_blueprint=topic_blueprint
    )

    port = config.get("approval_port", 5050)
    print("\n" + "=" * 72)
    print("  🎉 PIPELINE EXECUTION COMPLETE - VIDEO IS STAGED FOR APPROVAL")
    print("=" * 72)
    print(f"  Staged ID       : {staged_data['id']}")
    print(f"  Status          : {staged_data['status'].upper()} (Protected from auto-publish)")
    print(f"  Selected Title  : {staged_data['title']}")
    print(f"  Alternative 1   : {staged_data['title_alternatives'][1] if len(staged_data['title_alternatives']) > 1 else 'N/A'}")
    print(f"  Alternative 2   : {staged_data['title_alternatives'][2] if len(staged_data['title_alternatives']) > 2 else 'N/A'}")
    print(f"  Staged Folder   : {staged_data.get('dir_path', BASE_DIR / 'staged' / staged_data['id'])}")
    print("------------------------------------------------------------------------")
    print(f"  👉 1-CLICK APPROVAL DASHBOARD: http://127.0.0.1:{port}")
    print("     Open the URL above to review the video and click [🚀 APPROVE & PUBLISH LIVE].")
    print("=" * 72 + "\n")

    if launch_dashboard:
        import approval_dashboard
        approval_dashboard.run_dashboard(port=port)

    return staged_data

def main():
    parser = argparse.ArgumentParser(description="Apex Visual Studio - Autonomous YouTube Pipeline")
    parser.add_argument("--topic", type=str, default=None, help="Custom topic or niche search query")
    parser.add_argument("--voice", type=str, default=None, help="Edge-TTS voice identifier")
    parser.add_argument("--dashboard", action="store_true", help="Launch approval dashboard after rendering")
    parser.add_argument("--dashboard-only", action="store_true", help="Only launch approval dashboard web server")
    args = parser.parse_args()

    config = load_config()
    port = config.get("approval_port", 5050)

    if args.dashboard_only:
        import approval_dashboard
        approval_dashboard.run_dashboard(port=port)
    else:
        run_pipeline(topic_query=args.topic, voice_name=args.voice, launch_dashboard=args.dashboard)

if __name__ == "__main__":
    main()
