"""
HookLab Multi-Provider Free LLM Router (Synced with nejib1/Free-LLM Catalog)
Routes chat & JSON completions across OpenAI-compatible free LLM providers
(Free-LLM Router, Lapwing, Groq, Cerebras, Gemini, OpenRouter, NVIDIA NIM,
Kilo Gateway, Cohere, Mistral, and any catalog provider via FREE_LLM_<SLUG>_KEY)
with automatic 429 rate-limit cooldown, live catalog sync, and instant failover.
"""

from contextlib import contextmanager
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional

import config_loader

BASE_DIR = Path(__file__).resolve().parent
CATALOG_CACHE_PATH = BASE_DIR / "output" / "free_llm_catalog.json"
CATALOG_URLS = (
    "https://cdn.jsdelivr.net/gh/nejib1/Free-LLM@main/data/providers.json",
    "https://raw.githubusercontent.com/nejib1/Free-LLM/main/data/providers.json",
    "https://free-llm.com/catalog.json",
)
CATALOG_TTL_SECONDS = 24 * 3600

_LOCK = threading.Lock()
_THREAD_ENV = threading.local()
_COOLDOWN_UNTIL: dict[str, float] = {}
_LAST_SUCCESS: dict[str, str] = {"provider": "", "model": ""}
_PROBE_RESULTS: dict[str, dict] = {}
_LAST_PROBE_AT: str = ""

BYOK_ALLOWED_KEYS = {
    "GROQ_API_KEY",
    "CEREBRAS_API_KEY",
    "GEMINI_API_KEY",
    "OPENROUTER_API_KEY",
    "NVIDIA_API_KEY",
    "KILO_API_KEY",
    "COHERE_API_KEY",
    "MISTRAL_API_KEY",
    "POLLINATIONS_API_KEY",
    "FIREWORKS_API_KEY",
    "NOVITA_API_KEY",
    "FREE_LLM_ROUTER_URL",
    "FREE_LLM_ROUTER_KEY",
    "LAPWING_BASE_URL",
    "LAPWING_API_KEY",
    "OLLAMA_BASE_URL",
    "OLLAMA_MODEL",
}

LOCAL_ONLY_SLUGS = {
    "ollama", "lm-studio", "koboldcpp", "llama-cpp", "llamafile",
    "gpt4all", "jan-ai", "text-generation-webui", "bentoml",
}

ROUTER_TASK_MODELS = {
    "default": "auto",
    "fast": "auto:fast",
    "smart": "auto:smart",
    "long": "auto:long",
    "vision": "auto:vision",
    "coding": "auto:coding",
    "reasoning": "auto:reasoning",
}

# Maps nejib1/Free-LLM catalog slugs -> standard env key names + fallback models
KNOWN_CATALOG_ENV_MAP = {
    "groq-cloud": ("GROQ_API_KEY", "GROQ_MODEL", "llama-3.3-70b-versatile"),
    "cerebras": ("CEREBRAS_API_KEY", "CEREBRAS_MODEL", "llama-3.3-70b"),
    "google-ai-studio": ("GEMINI_API_KEY", "GEMINI_MODEL", "gemini-2.5-flash"),
    "openrouter": ("OPENROUTER_API_KEY", "OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free"),
    "nvidia-nim": ("NVIDIA_API_KEY", "NVIDIA_MODEL", "meta/llama-3.3-70b-instruct"),
    "kilo-gateway": ("KILO_API_KEY", "KILO_MODEL", "nvidia/nemotron-3.5-lightning:free"),
    "cohere": ("COHERE_API_KEY", "COHERE_MODEL", "command-a-03-2025"),
    "pollinations-ai": ("POLLINATIONS_API_KEY", "POLLINATIONS_MODEL", "openai/gpt-oss-20b"),
    "fireworks-ai": ("FIREWORKS_API_KEY", "FIREWORKS_MODEL", "accounts/fireworks/models/gpt-oss-120b"),
    "novita-ai": ("NOVITA_API_KEY", "NOVITA_MODEL", "meta-llama/llama-3.3-70b-instruct"),
    "mistral": ("MISTRAL_API_KEY", "MISTRAL_MODEL", "mistral-small-latest"),
}


def _env(key: str, default: str = "") -> str:
    overrides = getattr(_THREAD_ENV, "overrides", None)
    if isinstance(overrides, dict) and key in overrides:
        val = str(overrides.get(key) or "").strip()
        if val:
            return val
    config_loader.load_dotenv_once()
    return (os.environ.get(key) or default).strip()


def is_allowed_byok_key(key: str) -> bool:
    k = (key or "").strip().upper()
    return k in BYOK_ALLOWED_KEYS or bool(re.fullmatch(r"FREE_LLM_[A-Z0-9_]+_(KEY|MODEL)", k))


def mask_secret_value(key: str, value: str) -> str:
    val = (value or "").strip()
    if not val:
        return ""
    if key.endswith("_URL") or key.endswith("_MODEL"):
        return val
    if len(val) <= 8:
        return "*" * len(val)
    return f"{val[:4]}...{val[-4:]}"


def _clean_env_value(key: str, raw_val: Any) -> str:
    """Normalizes single-line env values and validates URL fields."""
    val = str(raw_val or "").replace("\r", " ").replace("\n", " ").strip()
    if not val:
        return ""
    if key.endswith("_URL"):
        low = val.lower()
        if not (low.startswith("http://") or low.startswith("https://")):
            return ""
    return val


def sanitize_byok_updates(updates: dict, existing: Optional[dict] = None) -> dict:
    """Merges allowed BYOK key updates; empty string removes a key."""
    merged = dict(existing or {})
    for raw_k, raw_v in (updates or {}).items():
        k = str(raw_k or "").strip().upper()
        if not is_allowed_byok_key(k):
            continue
        v = _clean_env_value(k, raw_v)
        if v:
            merged[k] = v
        else:
            merged.pop(k, None)
    return merged


def save_local_env_keys(updates: dict) -> list[str]:
    """Updates allowed LLM keys in .env and os.environ for local/owner mode."""
    env_path = BASE_DIR / ".env"
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    changed = []
    cleaned = {}
    for raw_k, raw_v in (updates or {}).items():
        k = str(raw_k or "").strip().upper()
        if is_allowed_byok_key(k):
            raw_s = str(raw_v or "").strip()
            v = _clean_env_value(k, raw_v)
            if raw_s and not v:
                continue
            cleaned[k] = v
            changed.append(k)
    if not cleaned:
        return []

    seen = set()
    new_lines = []
    for line in lines:
        stripped = line.strip()
        if "=" in line and not stripped.startswith("#"):
            k = line.split("=", 1)[0].strip().upper()
            if k in cleaned:
                new_lines.append(f"{k}={cleaned[k]}")
                seen.add(k)
                continue
        new_lines.append(line)
    for k, v in cleaned.items():
        if k not in seen:
            new_lines.append(f"{k}={v}")
        if v:
            os.environ[k] = v
        else:
            os.environ.pop(k, None)

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    return changed


@contextmanager
def use_user_keys(overrides: Optional[dict] = None):
    """Temporarily binds per-user BYOK keys/URLs to the current thread."""
    prev = getattr(_THREAD_ENV, "overrides", None)
    merged = dict(prev) if isinstance(prev, dict) else {}
    if isinstance(overrides, dict):
        for k, v in overrides.items():
            key_u = str(k or "").strip().upper()
            val_s = str(v or "").strip()
            if key_u and val_s and is_allowed_byok_key(key_u):
                merged[key_u] = val_s
    _THREAD_ENV.overrides = merged
    try:
        yield
    finally:
        _THREAD_ENV.overrides = prev


def _state_key(spec: dict) -> str:
    raw_k = str(spec.get("api_key") or "")
    kh = hashlib.sha1(raw_k.encode("utf-8")).hexdigest()[:6]
    return f"{spec['name']}@{kh}"


def _load_cached_catalog() -> dict:
    if CATALOG_CACHE_PATH.exists():
        try:
            return json.loads(CATALOG_CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def sync_free_llm_catalog(force: bool = False, timeout: float = 10.0) -> dict:
    """Fetches & caches the nightly nejib1/Free-LLM providers.json catalog."""
    cached = _load_cached_catalog()
    if not force and cached and CATALOG_CACHE_PATH.exists():
        age = time.time() - CATALOG_CACHE_PATH.stat().st_mtime
        if age < CATALOG_TTL_SECONDS:
            return cached

    for url in CATALOG_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "HookLab-Studio/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, dict) and isinstance(data.get("providers"), list):
                CATALOG_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
                CATALOG_CACHE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                return data
        except Exception:
            continue
    return cached


def _pick_catalog_chat_model(provider_entry: dict, fallback_model: str, task: str = "default") -> str:
    """Selects the best chat model from a catalog provider entry for the requested task."""
    chat_models = [
        m for m in (provider_entry.get("models") or [])
        if m.get("kind", "chat") == "chat" and m.get("id")
    ]
    if not chat_models:
        return fallback_model

    task_norm = (task or "default").lower()
    if task_norm == "vision":
        for m in chat_models:
            if m.get("vision"):
                return str(m["id"])
    elif task_norm == "long":
        ranked = sorted(chat_models, key=lambda m: int(m.get("context_tokens") or 0), reverse=True)
        if int(ranked[0].get("context_tokens") or 0) > 0:
            return str(ranked[0]["id"])
    elif task_norm == "fast":
        for tag_group in (("flash", "instant", "fast", "mini", "lite", "8b"), ("nano", "4b", "2b")):
            for m in chat_models:
                if any(tag in str(m["id"]).lower() for tag in tag_group):
                    return str(m["id"])
    elif task_norm == "smart":
        tiny_tags = ("0.8b", "2b", "4b", "nano", "micro")
        strong_tags = ("pro", "70b", "120b", "max", "ultra", "v4", "31b", "27b", "large")
        non_tiny = [m for m in chat_models if not any(t in str(m["id"]).lower() for t in tiny_tags)]
        for m in non_tiny:
            if any(tag in str(m["id"]).lower() for tag in strong_tags):
                return str(m["id"])
        if non_tiny:
            return str(non_tiny[0]["id"])

    return str(chat_models[0]["id"])


def _catalog_index() -> dict[str, dict]:
    cat = _load_cached_catalog()
    out = {}
    for p in cat.get("providers") or []:
        if p.get("slug") and p.get("openai_compatible"):
            out[p["slug"]] = p
    return out


def _provider_specs(task: str = "default") -> list[dict]:
    """Ordered provider chain built from configured env vars + cached Free-LLM catalog."""
    specs = []
    seen_names = set()
    catalog_by_slug = _catalog_index()
    task_norm = (task or "default").strip().lower()
    if task_norm not in ROUTER_TASK_MODELS:
        task_norm = "default"

    # 1. Local Free-LLM Router or Lapwing gateway (highest priority if configured)
    for env_url, env_key, env_model, name, default_model in (
        ("FREE_LLM_ROUTER_URL", "FREE_LLM_ROUTER_KEY", "FREE_LLM_ROUTER_MODEL", "free_llm_router", ROUTER_TASK_MODELS[task_norm]),
        ("LAPWING_BASE_URL", "LAPWING_API_KEY", "LAPWING_MODEL", "lapwing", "auto"),
        ("FREE_LLM_BASE_URL", "FREE_LLM_API_KEY", "FREE_LLM_MODEL", "custom_free_llm", "auto"),
    ):
        custom_base = _env(env_url)
        if custom_base:
            base = custom_base.rstrip("/")
            url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
            specs.append({
                "name": name,
                "url": url,
                "api_key": _env(env_key) or "local-free",
                "model": _env(env_model) or default_model,
            })
            seen_names.add(name)

    # 2. Known providers (with live catalog base_url & freshest chat model fallback)
    known_defaults = {
        "groq-cloud": "https://api.groq.com/openai/v1",
        "cerebras": "https://api.cerebras.ai/v1",
        "google-ai-studio": "https://generativelanguage.googleapis.com/v1beta/openai",
        "openrouter": "https://openrouter.ai/api/v1",
        "nvidia-nim": "https://integrate.api.nvidia.com/v1",
        "kilo-gateway": "https://ai-gateway.kilo.ai/api/v1",
        "cohere": "https://api.cohere.ai/compatibility/v1",
        "pollinations-ai": "https://gen.pollinations.ai/v1",
        "fireworks-ai": "https://api.fireworks.ai/inference/v1",
        "novita-ai": "https://api.novita.ai/v3/openai",
        "mistral": "https://api.mistral.ai/v1",
    }

    for slug, (key_env, model_env, default_model) in KNOWN_CATALOG_ENV_MAP.items():
        api_key = _env(key_env) or _env(f"FREE_LLM_{slug.upper().replace('-', '_')}_KEY")
        if not api_key:
            continue
        cat_entry = catalog_by_slug.get(slug, {})
        base = (cat_entry.get("openai_base_url") or cat_entry.get("base_url") or known_defaults[slug]).rstrip("/")
        if slug == "google-ai-studio" and not base.endswith("/openai"):
            base = f"{base}/openai"
        if slug == "cohere" and "compatibility" not in base:
            base = "https://api.cohere.ai/compatibility/v1"
        url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"

        chosen_model = _env(model_env)
        if not chosen_model:
            chosen_model = _pick_catalog_chat_model(cat_entry, default_model, task=task_norm) if cat_entry else default_model
        if slug == "google-ai-studio" and "live" in chosen_model.lower():
            chosen_model = "gemini-2.5-flash"

        spec = {"name": slug, "url": url, "api_key": api_key, "model": chosen_model}
        if slug == "openrouter":
            spec["extra_headers"] = {"HTTP-Referer": "https://hooklab.studio", "X-Title": "HookLab Studio"}
        specs.append(spec)
        seen_names.add(slug)

    # 3. Any other provider from the 88-provider catalog activated via FREE_LLM_<SLUG>_KEY
    for slug, cat_entry in catalog_by_slug.items():
        if slug in seen_names:
            continue
        norm = slug.upper().replace("-", "_")
        api_key = _env(f"FREE_LLM_{norm}_KEY")
        if not api_key:
            continue
        base = (cat_entry.get("openai_base_url") or cat_entry.get("base_url") or "").rstrip("/")
        if not base or "{" in base:
            continue
        url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
        model_id = _env(f"FREE_LLM_{norm}_MODEL") or _pick_catalog_chat_model(cat_entry, "", task=task_norm)
        if not model_id:
            continue
        specs.append({"name": slug, "url": url, "api_key": api_key, "model": model_id})
        seen_names.add(slug)

    # 4. Optional local Ollama OpenAI-compatible fallback when explicitly configured
    ollama_model = _env("OLLAMA_MODEL")
    ollama_base = _env("OLLAMA_BASE_URL")
    if ollama_model or ollama_base:
        base = (ollama_base or "http://127.0.0.1:11434/v1").rstrip("/")
        url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
        specs.append({
            "name": "ollama_local",
            "url": url,
            "api_key": "ollama",
            "model": ollama_model or "llama3.2",
        })

    return specs


def has_available_provider() -> bool:
    return len(_provider_specs()) > 0


def get_router_status() -> dict:
    now = time.time()
    specs = _provider_specs()
    providers = []
    with _LOCK:
        for s in specs:
            sk = _state_key(s)
            cd = max(0, int(_COOLDOWN_UNTIL.get(sk, 0.0) - now))
            probe = dict(_PROBE_RESULTS.get(sk) or {})
            providers.append({
                "name": s["name"],
                "model": s["model"],
                "status": "cooldown" if cd > 0 else "ready",
                "cooldown_seconds": cd,
                "probe_status": probe.get("status", "untested"),
                "latency_ms": probe.get("latency_ms"),
                "probe_error": probe.get("error", ""),
            })
        last = dict(_LAST_SUCCESS)
        last_probe_at = _LAST_PROBE_AT

    cat = _load_cached_catalog()
    cat_providers = cat.get("providers") or []
    no_card_free = sum(
        1 for p in cat_providers
        if p.get("openai_compatible")
        and p.get("slug") not in LOCAL_ONLY_SLUGS
        and p.get("signup_requirement") in ("no", "registration")
    )
    return {
        "configured_count": len(providers),
        "providers": providers,
        "last_success": last,
        "last_probe_at": last_probe_at,
        "catalog": {
            "synced": bool(cat_providers),
            "generated_at": cat.get("generated_at", ""),
            "provider_count": cat.get("provider_count", len(cat_providers)),
            "model_count": cat.get("model_count", 0),
            "openai_no_card_count": no_card_free,
        },
    }


def probe_providers(timeout: float = 6.0) -> dict:
    """Probes all configured providers with a minimal completion to detect dead keys & latency."""
    global _LAST_PROBE_AT
    specs = _provider_specs(task="fast")
    for spec in specs:
        sk = _state_key(spec)
        started = time.perf_counter()
        try:
            _post_openai_chat(
                spec,
                system_prompt="Reply with OK.",
                user_prompt="ping",
                temperature=0.0,
                max_tokens=4,
                timeout=timeout,
            )
            latency_ms = int((time.perf_counter() - started) * 1000)
            with _LOCK:
                _COOLDOWN_UNTIL.pop(sk, None)
                _PROBE_RESULTS[sk] = {"status": "ok", "latency_ms": latency_ms, "error": ""}
        except urllib.error.HTTPError as he:
            latency_ms = int((time.perf_counter() - started) * 1000)
            if he.code in (401, 403):
                cd, p_status = 600, "auth_error"
            elif he.code == 429:
                cd, p_status = 60, "rate_limited"
            else:
                cd, p_status = 30, "http_error"
            _mark_cooldown(sk, cd)
            with _LOCK:
                _PROBE_RESULTS[sk] = {
                    "status": p_status,
                    "latency_ms": latency_ms,
                    "error": f"HTTP {he.code}",
                }
        except Exception as exc:
            latency_ms = int((time.perf_counter() - started) * 1000)
            _mark_cooldown(sk, 30)
            with _LOCK:
                _PROBE_RESULTS[sk] = {
                    "status": "error",
                    "latency_ms": latency_ms,
                    "error": str(exc)[:120],
                }

    with _LOCK:
        _LAST_PROBE_AT = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return get_router_status()


def get_catalog_recommendations(no_card_only: bool = True, limit: int = 20) -> list[dict]:
    """Returns curated OpenAI-compatible providers from the synced Free-LLM catalog."""
    cat = _load_cached_catalog()
    cat_order = {"permanent": 0, "renewable": 1, "trial_credit": 2}
    items = []
    for p in cat.get("providers") or []:
        slug = p.get("slug") or ""
        if not slug or slug in LOCAL_ONLY_SLUGS or not p.get("openai_compatible"):
            continue
        signup = p.get("signup_requirement") or ""
        if no_card_only and signup not in ("no", "registration"):
            continue
        base = (p.get("openai_base_url") or p.get("base_url") or "").strip()
        if not base or "{" in base:
            continue
        env_key = KNOWN_CATALOG_ENV_MAP[slug][0] if slug in KNOWN_CATALOG_ENV_MAP else f"FREE_LLM_{slug.upper().replace('-', '_')}_KEY"
        chat_models = [m.get("id") for m in (p.get("models") or []) if m.get("kind", "chat") == "chat" and m.get("id")]
        items.append({
            "slug": slug,
            "name": p.get("name") or slug,
            "category": p.get("category") or "unknown",
            "signup_requirement": signup,
            "rate_limit": p.get("rate_limit") or "",
            "daily_limit": p.get("daily_limit") or "",
            "key_help_url": p.get("key_help_url") or p.get("url") or "",
            "env_key": env_key,
            "top_models": chat_models[:4],
        })
    items.sort(key=lambda x: (cat_order.get(x["category"], 9), 0 if x["slug"] in KNOWN_CATALOG_ENV_MAP else 1, x["name"]))
    return items[: max(1, int(limit or 20))]


def _mark_cooldown(provider_name: str, seconds: int):
    with _LOCK:
        _COOLDOWN_UNTIL[provider_name] = time.time() + seconds


def _post_openai_chat(spec: dict, system_prompt: str, user_prompt: str, temperature: float, max_tokens: int, timeout: float) -> str:
    payload = {
        "model": spec["model"],
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {
        "Authorization": f"Bearer {spec['api_key']}",
        "Content-Type": "application/json",
        "User-Agent": "HookLab-Studio/1.0",
    }
    headers.update(spec.get("extra_headers") or {})
    req = urllib.request.Request(
        spec["url"],
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    choices = data.get("choices") or []
    if not choices:
        raise ValueError("Empty choices from provider")
    content = (choices[0].get("message") or {}).get("content") or ""
    if not content.strip():
        raise ValueError("Empty message content from provider")
    return content.strip()


def chat_completion(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.5,
    max_tokens: int = 500,
    timeout: float = 12.0,
    task: str = "default",
) -> Optional[str]:
    """Tries configured providers in order, failing over automatically on 429/5xx/timeouts."""
    specs = _provider_specs(task=task)
    if not specs:
        return None

    now = time.time()
    for spec in specs:
        name = spec["name"]
        sk = _state_key(spec)
        with _LOCK:
            if _COOLDOWN_UNTIL.get(sk, 0.0) > now:
                continue
        try:
            text = _post_openai_chat(spec, system_prompt, user_prompt, temperature, max_tokens, timeout)
            with _LOCK:
                _LAST_SUCCESS["provider"] = name
                _LAST_SUCCESS["model"] = spec["model"]
            return text
        except urllib.error.HTTPError as he:
            cd = 600 if he.code in (401, 403) else (60 if he.code == 429 else 25)
            _mark_cooldown(sk, cd)
            print(f"[llm_router] {name} HTTP {he.code} -> cooldown {cd}s, failing over...")
        except Exception as exc:
            _mark_cooldown(sk, 20)
            print(f"[llm_router] {name} failed ({exc}) -> failing over...")
    return None


def _extract_json_payload(raw_text: str) -> Any:
    cleaned = (raw_text or "").strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, flags=re.IGNORECASE)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        return json.loads(cleaned)
    except Exception:
        pass
    for open_ch, close_ch in (("{", "}"), ("[", "]")):
        start = cleaned.find(open_ch)
        end = cleaned.rfind(close_ch)
        if start != -1 and end > start:
            try:
                return json.loads(cleaned[start : end + 1])
            except Exception:
                pass
    return None


def chat_json(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.35,
    max_tokens: int = 600,
    timeout: float = 12.0,
    task: str = "default",
) -> Any:
    """Calls chat_completion and parses the returned JSON payload cleanly."""
    raw = chat_completion(
        system_prompt=system_prompt + "\nReturn ONLY valid JSON with no markdown commentary.",
        user_prompt=user_prompt,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
        task=task,
    )
    if not raw:
        return None
    return _extract_json_payload(raw)
