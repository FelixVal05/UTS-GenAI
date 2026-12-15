from google import genai
from google.genai import types
from groq import Groq
import httpx

from ..config import settings

GEMINI_MODEL = settings.gemini_model
GROQ_MODEL = settings.groq_model
OLLAMA_BASE_URL = (settings.ollama_base_url or "").strip().rstrip("/")
OLLAMA_MODEL = settings.ollama_model
OLLAMA_API_KEY = settings.ollama_api_key or "ollama"
OLLAMA_TIMEOUT_S = 25.0

GEMINI_TIMEOUT_MS = 12000  # batas ketat: lewat ini langsung fallback ke Groq

_gemini = (
    genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(
            timeout=GEMINI_TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(attempts=1),  # tanpa retry otomatis
        ),
    )
    if settings.gemini_api_key
    else None
)
_groq = (
    Groq(api_key=settings.groq_api_key, timeout=25, max_retries=1)
    if settings.groq_api_key
    else None
)


def _call_gemini(system: str, messages: list[dict], temperature: float) -> str:
    contents = [
        types.Content(
            role="user" if m["role"] == "user" else "model",
            parts=[types.Part(text=m["content"])],
        )
        for m in messages
    ]
    resp = _gemini.models.generate_content(
        model=GEMINI_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=system, temperature=temperature
        ),
    )
    return (resp.text or "").strip()


def _call_groq(system: str, messages: list[dict], temperature: float) -> str:
    msgs = [{"role": "system", "content": system}]
    for m in messages:
        msgs.append(
            {
                "role": "user" if m["role"] == "user" else "assistant",
                "content": m["content"],
            }
        )
    resp = _groq.chat.completions.create(
        model=GROQ_MODEL, messages=msgs, temperature=temperature
    )
    return (resp.choices[0].message.content or "").strip()


def _call_ollama(system: str, messages: list[dict], temperature: float) -> str:
    msgs = [{"role": "system", "content": system}]
    for m in messages:
        msgs.append(
            {
                "role": "user" if m["role"] == "user" else "assistant",
                "content": m["content"],
            }
        )
    headers = {"Authorization": f"Bearer {OLLAMA_API_KEY}"}
    resp = httpx.post(
        f"{OLLAMA_BASE_URL}/chat/completions",
        headers=headers,
        json={"model": OLLAMA_MODEL, "messages": msgs, "temperature": temperature},
        timeout=OLLAMA_TIMEOUT_S,
    )
    resp.raise_for_status()
    data = resp.json()
    return (data["choices"][0]["message"]["content"] or "").strip()


def available_providers() -> list[str]:
    out = []
    if _gemini:
        out.append("gemini")
    if _groq:
        out.append("groq")
    if OLLAMA_BASE_URL:
        out.append("ollama")
    return out


def chat(
    system: str,
    messages: list[dict],
    temperature: float = 0.7,
    preferred_provider: str | None = None,
) -> tuple[str, str]:
    """
    messages: [{"role": "user"|"ai", "content": "..."}]
    preferred_provider: "auto" | "gemini" | "groq" | "ollama"
    return: (teks_balasan, provider) -> provider = "gemini" | "groq" | "ollama"
    """
    pref = (preferred_provider or "auto").lower().strip()
    if pref == "ollama":
        order = ["ollama", "gemini", "groq"]
    elif pref == "groq":
        order = ["groq", "gemini", "ollama"]
    elif pref == "gemini":
        order = ["gemini", "groq", "ollama"]
    else:
        order = ["gemini", "groq", "ollama"]

    runners = {
        "gemini": (_gemini is not None, _call_gemini),
        "groq": (_groq is not None, _call_groq),
        "ollama": (bool(OLLAMA_BASE_URL), _call_ollama),
    }

    errors = []
    for name in order:
        enabled, fn = runners[name]
        if not enabled:
            continue
        try:
            text = fn(system, messages, temperature)
            if text:
                return text, name
            errors.append(f"{name}: respons kosong")
            print(f"[llm] {name} mengembalikan teks kosong")
        except Exception as e:
            errors.append(f"{name}: {e}")
            print(f"[llm] {name} gagal: {e}")

    raise RuntimeError("Semua LLM gagal -> " + " | ".join(errors))
