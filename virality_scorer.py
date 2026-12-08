"""
HookLab AI Virality Scorer (Opus Clip Style 0-100)
Evaluates every generated Short across 4 retention pillars:
1. Hook (0-25): First-3-second curiosity, urgency, and immediate speech density.
2. Flow (0-25): Word-per-minute pacing sweet spot (135-195 WPM) & optimal duration.
3. Engagement (0-25): Vocal energy dynamics, emotional triggers, and YouTube heatmap replay spike.
4. Trend (0-25): Topic/creator punchiness, shareability, and visual/face presence.
"""

import re

HOOK_TRIGGER_WORDS = {
    "wait", "watch", "never", "nobody", "insane", "crazy", "secret", "actually",
    "why", "how", "what", "stop", "listen", "bro", "wtf", "omg", "unbelievable",
    "impossible", "million", "dollar", "goal", "win", "lose", "shocked", "finally",
    "exposed", "truth", "mistake", "warning", "real", "legend", "goat", "dead",
    # Multilingual / Hindi / Hinglish / Spanish hooks
    "bhai", "yaar", "dekho", "suno", "kya", "sach", "arre", "ruko", "कभी", "देखो", "भाई", "सुनो",
    "mira", "nunca", "nadie", "secreto", "increible", "verdad",
}

EMOTION_WORDS = {
    "no", "yes", "oh", "god", "damn", "insane", "cooked", "wild", "fire", "goat",
    "respect", "crazy", "scary", "funny", "laugh", "cry", "win", "clutch", "save",
    "bang", "boom", "shocking", "genius", "savage", "cold", "unreal", "massive",
    "pagal", "kamaal", "bawal", "khatarnak", "पागल", "कमाल", "बवाल", "खतरनाक", "loco", "brutal",
}

TREND_ENTITIES = {
    "speed", "ishowspeed", "ronaldo", "cr7", "messi", "mrbeast", "kai", "cenat",
    "mbappe", "yamal", "neymar", "podcast", "money", "ai", "million", "world",
    "champions", "football", "soccer", "viral", "record", "challenge",
}


def _clamp(val: float, low: float, high: float) -> int:
    return int(round(max(low, min(high, val))))


def _ai_retention_adjustment(transcript_text: str, title: str, duration: float) -> dict | None:
    """Optionally evaluates curiosity gap & narrative payoff using free LLM router."""
    try:
        import llm_router
        if not llm_router.has_available_provider():
            return None
        res = llm_router.chat_json(
            "You evaluate YouTube Shorts / Reels retention potential. Return JSON: {\"hook_delta\": int (-3..4), \"engagement_delta\": int (-3..4), \"insight\": str (max 65 chars)}.",
            f"Title: {title[:100]}\nDuration: {duration:.0f}s\nTranscript: {transcript_text[:800]}",
            temperature=0.25,
            max_tokens=160,
            timeout=8.0,
            task="smart",
        )
        return res if isinstance(res, dict) else None
    except Exception:
        return None


def score_clip(
    transcript_text: str = "",
    duration: float = 35.0,
    audio_energy: float = 0.0,
    heatmap_value: float = 0.0,
    title: str = "",
    has_face: bool = True,
    use_ai: bool = False,
) -> dict:
    """Computes an Opus-style 0-100 Virality Score with 4 pillar breakdowns."""
    clean_text = (transcript_text or "").strip()
    words = re.findall(r"\w+", clean_text.lower(), flags=re.UNICODE)
    word_count = len(words)
    dur = max(5.0, float(duration or 35.0))
    wpm = round((word_count / dur) * 60.0) if word_count > 0 else 0

    reasons = []

    # 1. HOOK SCORE (0-25): Opening 10 words + title hook
    first_words = words[:12]
    hook_hits = sum(1 for w in first_words if w in HOOK_TRIGGER_WORDS)
    title_words = set(re.findall(r"\w+", (title or "").lower(), flags=re.UNICODE))
    title_hook_hits = len(title_words & HOOK_TRIGGER_WORDS)

    if word_count == 0:
        hook_score = 16 if audio_energy >= 600 else 11
    else:
        hook_score = 13 + min(7, hook_hits * 3) + min(5, title_hook_hits * 2)
        if "?" in clean_text[:80] or "!" in clean_text[:80]:
            hook_score += 2
    hook_score = _clamp(hook_score, 8, 25)
    if hook_score >= 21:
        reasons.append("Strong opening hook & curiosity trigger")
    elif hook_score <= 13:
        reasons.append("Add a stronger 2-second hook banner")

    # 2. FLOW & PACING SCORE (0-25): Ideal Shorts WPM (135-195) + duration (22-52s)
    if word_count == 0:
        flow_score = 17 if 18 <= dur <= 48 else 14
    else:
        if 135 <= wpm <= 195:
            wpm_pts = 17
            reasons.append(f"Ideal Shorts pacing ({wpm} WPM)")
        elif 105 <= wpm < 135 or 195 < wpm <= 225:
            wpm_pts = 14
        else:
            wpm_pts = 10
        dur_pts = 8 if 20 <= dur <= 50 else (6 if 15 <= dur <= 60 else 4)
        flow_score = wpm_pts + dur_pts
    flow_score = _clamp(flow_score, 8, 25)

    # 3. ENGAGEMENT & EMOTION SCORE (0-25): Audio energy + heatmap spike + emotion words
    emotion_hits = sum(1 for w in words if w in EMOTION_WORDS)
    if audio_energy >= 1800:
        energy_pts = 12
        reasons.append("High vocal energy & hype delivery")
    elif audio_energy >= 900:
        energy_pts = 10
    elif audio_energy >= 350:
        energy_pts = 8
    else:
        energy_pts = 6

    heatmap_pts = min(7, round(float(heatmap_value or 0.0) * 7.0))
    if heatmap_pts >= 5:
        reasons.append("Matches YouTube Most-Replayed spike")
    emotion_pts = min(6, emotion_hits * 2) if word_count > 0 else 4
    engagement_score = _clamp(energy_pts + heatmap_pts + emotion_pts, 8, 25)

    # 4. TREND & SHAREABILITY SCORE (0-25): Entity recognition + visual face lock
    combined_tokens = set(words) | title_words
    trend_hits = len(combined_tokens & TREND_ENTITIES)
    face_pts = 7 if has_face else 4
    trend_pts = min(10, 4 + trend_hits * 3)
    share_pts = 8 if (title and len(title) >= 18) else 6
    trend_score = _clamp(face_pts + trend_pts + share_pts, 9, 25)
    if trend_hits >= 1:
        reasons.append("High-demand creator/topic keywords")

    overall = _clamp(hook_score + flow_score + engagement_score + trend_score, 35, 99)
    if overall >= 88:
        grade = "S"
    elif overall >= 76:
        grade = "A"
    elif overall >= 62:
        grade = "B"
    else:
        grade = "C"

    if not reasons:
        reasons.append("Balanced vertical Short structure")

    ai_scored = False
    if use_ai and word_count >= 8:
        ai_adj = _ai_retention_adjustment(clean_text, title, dur)
        if ai_adj:
            try:
                h_delta = max(-3, min(4, int(ai_adj.get("hook_delta", 0))))
                e_delta = max(-3, min(4, int(ai_adj.get("engagement_delta", 0))))
                hook_score = _clamp(hook_score + h_delta, 8, 25)
                engagement_score = _clamp(engagement_score + e_delta, 8, 25)
                overall = _clamp(hook_score + flow_score + engagement_score + trend_score, 35, 99)
                if overall >= 88:
                    grade = "S"
                elif overall >= 76:
                    grade = "A"
                elif overall >= 62:
                    grade = "B"
                else:
                    grade = "C"
                insight = str(ai_adj.get("insight") or "").strip()[:75]
                if insight:
                    reasons.insert(0, insight)
                ai_scored = True
            except (TypeError, ValueError):
                pass

    return {
        "overall_score": overall,
        "grade": grade,
        "breakdown": {
            "hook": hook_score,
            "flow": flow_score,
            "engagement": engagement_score,
            "trend": trend_score,
        },
        "wpm": wpm,
        "ai_scored": ai_scored,
        "reasons": reasons[:3],
        "summary": " • ".join(reasons[:3]),
    }


def score_staged_manifest(manifest: dict) -> dict:
    """Returns existing virality_score from manifest or computes one on-the-fly."""
    if isinstance(manifest.get("virality_score"), dict) and "overall_score" in manifest["virality_score"]:
        return manifest["virality_score"]

    return score_clip(
        transcript_text=manifest.get("transcript", ""),
        duration=manifest.get("duration", 35),
        audio_energy=manifest.get("audio_energy", 800),
        heatmap_value=manifest.get("heatmap_value", 0.5),
        title=manifest.get("title", ""),
        has_face=manifest.get("has_face", True),
    )
