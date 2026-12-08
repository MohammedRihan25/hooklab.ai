"""
Human-Written Natural Copywriter Engine for Prime Pulse Clips
Generates authentic, relatable, creator-style social copy:
- Natural Gen-Z / Streamer voice (zero corporate bot slop)
- High-converting Instagram Reel & YouTube Shorts captions
- Comment-farming Pinned Comment suggestions
- Relatable hook banner phrases
- Natural lowercase / conversational title variations
"""

import random
import re
from typing import Dict, List, Optional

CREATOR_PERSONAS = {
    "ronaldo": {
        "keywords": ["ronaldo", "cr7", "cristiano", "al nassr", "portugal", "obrigado"],
        "tone": "legendary_hype",
        "hooks": [
            "NEVER doubt Cristiano Ronaldo under pressure 🥶",
            "Ronaldo silenced the entire stadium in seconds 🐐",
            "Why everyone fears CR7 in clutch moments ⚡",
            "The coldest Ronaldo moment you'll see today 👑",
            "Is Cristiano Ronaldo still unmatched in big games? 🤔",
        ],
        "comment_baits": [
            "Is this Ronaldo's coldest moment? Drop your rating 1-10 🐐",
            "One word for CR7 right now 👇",
            "Who else steps up in clutch moments like Ronaldo? ⚡",
        ],
        "tags": ["#ronaldo", "#cr7", "#football", "#shorts"]
    },
    "football": {
        "keywords": [
            "messi", "inter miami", "barcelona", "barca", "real madrid", "yamal", "pedri",
            "mbappe", "bellingham", "vinicius", "haaland", "neymar", "football", "soccer",
            "ucl", "champions league", "la liga", "premier league", "goal", "golazo", "comeback"
        ],
        "tone": "football_storytelling",
        "hooks": [
            "NEVER doubt them under pressure 🤯",
            "The way he controls the ball is unreal 🥶",
            "One of the coldest football moments this season ⚡",
            "They were celebrating way too early... 💀",
            "Is he the most underrated player right now? 🤔",
        ],
        "comment_baits": [
            "Rate this play 1-10 honestly 👇",
            "Who's the best in the world right now? 🤔",
            "Did they deserve this comeback? Be real ⚽",
        ],
        "tags": ["#football", "#soccer", "#goals", "#shorts"]
    },
    "speed": {
        "keywords": ["speed", "ishowspeed", "barking"],
        "tone": "chaotic_hype",
        "hooks": [
            "Speed really thought he could get away with this 💀",
            "IShowSpeed lost his entire mind on stream 😭",
            "Ain't no way Speed actually tried this live 🚨",
            "Bro's reaction at the end had me crying 💀",
            "Who let Speed cook right here 😭",
        ],
        "comment_baits": [
            "Rate Speed's reaction 1-10 honestly 💀",
            "What would you do in his position?? 😭",
            "First person to catch what he yelled gets pinned 👇",
        ],
        "tags": ["#ishowspeed", "#speed", "#streamer", "#shorts"]
    },
    "kai": {
        "keywords": ["kai", "cenat", "kaicenat"],
        "tone": "chaotic_hype",
        "hooks": [
            "Kai Cenat could NOT believe what just happened 💀",
            "This stream moment broke the entire chat 😭",
            "Nobody expected this to happen on Kai's stream 🚨",
        ],
        "comment_baits": [
            "Rate this stream clip 1-10 💀",
            "Chat went crazy right here — thoughts? 👇",
        ],
        "tags": ["#kaicenat", "#twitch", "#streamer", "#shorts"]
    },
    "jynxzi": {
        "keywords": ["jynxzi", "r6", "rainbow six", "siege"],
        "tone": "gaming_chaos",
        "hooks": [
            "Jynxzi completely lost it over this play 💀",
            "How did Jynxzi react that fast?! ⚡",
            "Ain't no way this happened in ranked 😭",
        ],
        "comment_baits": [
            "Was that a clean clutch or pure luck? 💀",
            "Rate Jynxzi's reaction 1-10 👇",
        ],
        "tags": ["#jynxzi", "#r6", "#gaming", "#shorts"]
    },
    "caseoh": {
        "keywords": ["caseoh", "case oh"],
        "tone": "gaming_chaos",
        "hooks": [
            "CaseOh's chat pushed him over the edge again 💀",
            "CaseOh could NOT believe what he just read 😭",
            "This CaseOh clip never gets old 🚨",
        ],
        "comment_baits": [
            "Chat is undefeated for this 💀",
            "Rate CaseOh's reaction 1-10 👇",
        ],
        "tags": ["#caseoh", "#gaming", "#funny", "#shorts"]
    },
    "mrbeast": {
        "keywords": ["mrbeast", "beast", "jimmy", "challenge", "giveaway", "money"],
        "tone": "insane_scale",
        "hooks": [
            "mrbeast really dropped this like it was nothing 🤯",
            "bro couldn't believe what just happened 💀",
            "the craziest 30 seconds in mrbeast history 💰",
            "watch the guy's face when he realized 😭",
            "this actually broke the entire challenge 🚨"
        ],
        "comment_baits": [
            "what would YOU do with that money?? 💰",
            "did he deserve to win or lose? be real 💀",
            "would you survive this challenge for $100k? 🤯"
        ],
        "tags": ["#mrbeast", "#beast", "#challenge", "#money", "#viral", "#foryou", "#explore"]
    },
    "gta": {
        "keywords": ["gta", "vice city", "gta 6", "grand theft auto", "rockstar", "heist"],
        "tone": "gaming_chaos",
        "hooks": [
            "bro discovered this easter egg and lost his mind 💀",
            "ain't no way rockstar actually put this in gta 😭",
            "bro was not supposed to see this in vice city 🚨",
            "his driving had me wheezing the whole time 😭",
            "watch the police reaction at the end lmaooo 💀"
        ],
        "comment_baits": [
            "rate his getaway driving 1-10 honestly 💀",
            "did you know about this easter egg?? be honest 🎮",
            "first person to guess what car that is gets pinned 🚗"
        ],
        "tags": ["#gta6", "#gta", "#vicecity", "#gtaviral", "#gaming", "#gamer", "#trending"]
    },
    "general": {
        "keywords": [],
        "tone": "viral_organic",
        "hooks": [
            "bro thought he had it all figured out 💀",
            "the way this ended is actually foul 😭",
            "ain't no way this happened in real life 💀",
            "watch till the end bro was NOT ready 😭",
            "who else gasped at the exact same moment?? 🚨",
            "bro fought for his life and still lost 💀"
        ],
        "comment_baits": [
            "rate this moment 1-10 in the comments 💀",
            "who do you think was right here? be real 😭",
            "first person to notice the detail at 0:15 gets pinned 📌",
            "tag someone who would definitely do this 💀"
        ],
        "tags": ["#shorts", "#reels", "#viral", "#explorepage", "#trending", "#fyp", "#funny"]
    }
}

PERSONA_CATEGORY_IDS = {
    "ronaldo": "17",
    "football": "17",
    "jynxzi": "20",
    "caseoh": "20",
    "gta": "20",
    "speed": "24",
    "kai": "24",
    "mrbeast": "24",
    "general": "24",
}


def detect_persona_with_name(title: str, transcript: str = ""):
    combined = f"{title.lower()} {transcript.lower()}"
    for name, data in CREATOR_PERSONAS.items():
        if name == "general":
            continue
        for kw in data["keywords"]:
            if re.search(r"\b" + re.escape(kw) + r"\b", combined):
                return name, data
    return "general", CREATOR_PERSONAS["general"]


def detect_persona(title: str, transcript: str = "") -> Dict:
    _, data = detect_persona_with_name(title, transcript)
    return data

def _clean_match_subject(source_title: str) -> str:
    """Strips boilerplate tags like 'HIGHLIGHTS |', '| LaLiga', emojis to extract core subject."""
    cleaned = re.sub(r"\b(?:HIGHLIGHTS|INSIDE TRAINING|LALIGA|UCL|MD\d+|20\d{2}/\d{2})\b", " ", source_title or "", flags=re.IGNORECASE)
    cleaned = re.sub(r"[🔴🔵🟡⚡💥⚽🏆\[\]\(\)\{\}\|]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -–—|:")
    return cleaned


def generate_natural_titles(source_title: str, clip_num: int = 1, total_clips: int = 1, transcript: str = "") -> List[str]:
    """
    Generates natural, unique, match/creator-specific titles rotated by `clip_num`
    so multiple clips from the same source video never share duplicate titles.
    """
    persona = detect_persona(source_title, transcript)
    hooks = persona["hooks"]
    tag_suffix = " ".join(persona["tags"][:3])

    subject = _clean_match_subject(source_title)
    short_subject = " ".join(subject.split()[:7]) if subject else "This Match"

    idx = max(0, clip_num - 1)
    rotated_hook = hooks[idx % len(hooks)]
    alt_hook = hooks[(idx + 1) % len(hooks)]

    # Build match-specific angle templates rotated per clip_num
    if persona is CREATOR_PERSONAS["football"] or persona is CREATOR_PERSONAS["ronaldo"]:
        specific_angles = [
            f"{short_subject} — watch this moment 🥶",
            f"How {short_subject} completely flipped ⚡",
            f"The detail everyone missed in {short_subject} 👀",
            f"{short_subject}: pure pitch composure 🔥",
        ]
    elif persona is CREATOR_PERSONAS["speed"] or persona is CREATOR_PERSONAS["kai"]:
        specific_angles = [
            f"{short_subject} went completely off the rails 💀",
            f"Wait for his reaction in {short_subject} 😭",
            f"Clip {clip_num} from {short_subject} had me crying ⚡",
            f"Nobody was ready for this in {short_subject} 🚨",
        ]
    else:
        specific_angles = [
            f"{short_subject} — watch what happens next 🤯",
            f"This moment in {short_subject} hit different ⚡",
            f"Wait until the final seconds of {short_subject} 👀",
            f"{rotated_hook}",
        ]

    v1 = f"{specific_angles[idx % len(specific_angles)]} | {tag_suffix}".strip()
    v2 = f"{rotated_hook} ({short_subject[:32]}) | {tag_suffix}".strip()

    t_words = [w for w in (transcript or "").split() if w][:9]
    if len(t_words) >= 5:
        quote = " ".join(t_words).strip()
        if len(quote) > 65:
            quote = quote[:62].rstrip() + "..."
        return [quote, v1, v2]
    v3 = f"{alt_hook} | {tag_suffix}".strip()

    v4 = f"{short_subject[:48]} ⚡ | {tag_suffix}".strip()

    # Deduplicate while preserving order
    unique: List[str] = []
    for cand in (v1, v2, v3, v4):
        if cand and cand not in unique:
            unique.append(cand)
    return unique


def _generate_ai_social_fields(source_title: str, transcript: str) -> Optional[Dict]:
    """Uses llm_router (free OpenAI-compatible providers) to craft transcript-grounded viral copy."""
    clean_t = (transcript or "").strip()
    if len(clean_t.split()) < 6:
        return None
    try:
        import llm_router
        if not llm_router.has_available_provider():
            return None
        sys_p = (
            "You are an expert short-form viral video strategist (YouTube Shorts & Instagram Reels). "
            "Write punchy, authentic, human-sounding titles and hooks strictly grounded in the clip transcript. "
            "Return JSON with keys: titles (list of 3 strings under 75 chars), pinned_comment (1 engaging question string), "
            "hook_banner (3-5 uppercase words), tags (list of 5-7 lowercase tags without #), "
            "and category_id ('17' sports, '20' gaming, '22' people/blogs, '24' entertainment, '28' tech)."
        )
        usr_p = f"Source title: {source_title[:120]}\nClip transcript: {clean_t[:900]}"
        res = llm_router.chat_json(sys_p, usr_p, temperature=0.5, max_tokens=450, timeout=10.0, task="smart")
        if not isinstance(res, dict):
            return None
        titles = [str(t).strip()[:90] for t in (res.get("titles") or []) if str(t).strip()][:4]
        if not titles:
            return None
        tags = [re.sub(r"[^a-zA-Z0-9_]", "", str(t).lstrip("#")).lower() for t in (res.get("tags") or [])]
        tags = [t for t in tags if t][:7]
        cat = str(res.get("category_id") or "").strip()
        if cat not in {"17", "20", "22", "24", "28"}:
            cat = None
        return {
            "titles": titles,
            "pinned_comment": str(res.get("pinned_comment") or "").strip()[:140],
            "hook_banner": str(res.get("hook_banner") or "").strip()[:45],
            "tags": tags,
            "category_id": cat,
        }
    except Exception as exc:
        print(f"[human_copywriter] AI copy fallback ({exc})")
        return None


def generate_human_social_package(
    source_title: str,
    clip_num: int = 1,
    total_clips: int = 1,
    transcript: str = "",
    channel_handle: Optional[str] = None
) -> Dict:
    """
    Generates full social media package with authentic human copywriting:
    - Uses transcript-grounded free LLM copy when configured, falling back to creator templates.
    """
    persona_name, persona = detect_persona_with_name(source_title, transcript)
    titles = generate_natural_titles(source_title, clip_num, total_clips, transcript)
    bait = persona["comment_baits"][(max(0, clip_num - 1)) % len(persona["comment_baits"])]
    tags = list(persona["tags"])
    random.shuffle(tags)
    banner_options = [
        "WAIT TILL THE END 💀",
        "BRO WAS NOT READY 😭",
        "NOBODY EXPECTED THIS 🚨",
        "WATCH HIS REACTION 💀",
        "AIN'T NO WAY 😭",
        "BRO LOST HIS MIND ⚡"
    ]
    hook_banner = random.choice(banner_options)
    category_id = PERSONA_CATEGORY_IDS.get(persona_name, "24")

    ai_fields = _generate_ai_social_fields(source_title, transcript)
    if ai_fields:
        titles = ai_fields["titles"]
        if ai_fields["pinned_comment"]:
            bait = ai_fields["pinned_comment"]
        if ai_fields["hook_banner"]:
            hook_banner = ai_fields["hook_banner"]
        if ai_fields["tags"]:
            tags = [f"#{t}" for t in ai_fields["tags"]]
        if ai_fields["category_id"] and persona_name == "general":
            category_id = ai_fields["category_id"]

    selected_title = titles[0]
    selected_tags = " ".join(tags[:6])
    hook_line = selected_title.split(" | ")[0]

    # Natural Instagram Reel caption (Aesthetic line breaks, minimal clean tags)
    ig_caption = (
        f"{hook_line}\n\n"
        f"{bait}\n\n"
        f".\n"
        f".\n"
        f"{selected_tags}"
    )

    clean_handle = (channel_handle or "").strip()
    if clean_handle and clean_handle.upper() != "HOOKLAB":
        follow_line = f"⚡ Follow {clean_handle} for daily moments!\n\n"
    else:
        follow_line = ""

    # Natural YouTube Shorts description
    yt_description = (
        f"{hook_line}\n\n"
        f"💬 {bait}\n\n"
        f"{follow_line}"
        f"{selected_tags}"
    )

    # Pinned comment ready to farm engagement
    pinned_comment = f"{bait}"

    return {
        "titles": titles,
        "selected_title": selected_title,
        "ig_caption": ig_caption,
        "yt_description": yt_description,
        "pinned_comment": pinned_comment,
        "hook_banner": hook_banner,
        "tags": [t.replace("#", "") for t in tags[:7]],
        "category_id": category_id,
        "persona_name": persona_name,
        "ai_powered": bool(ai_fields),
    }
