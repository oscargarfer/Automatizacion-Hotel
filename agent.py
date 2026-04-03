"""
Conversational AI agent for the Hotel AI system.

Pipeline (in order):
1. Rule-based keyword matching against reglamento.json  → instant, zero cost
2. Ollama local LLM (if running)                        → richer answers
3. Human fallback                                       → alert created in caller
"""

import json
import logging
import os
import re
from typing import Optional

import requests

from config import Config

logger = logging.getLogger(__name__)

FALLBACK_MSG = (
    "I'm going to transfer your query to our human team. "
    "They will get in touch with you shortly.\n"
    "/ Voy a transferir tu consulta a nuestro equipo humano. "
    "Se pondrán en contacto contigo enseguida."
)

# Phrases that signal the LLM doesn't know the answer
_UNCERTAINTY_PHRASES = (
    "i don't know", "i do not know", "i'm not sure", "i am not sure",
    "cannot answer", "can't answer", "no information", "not in my",
    "outside my knowledge", "i'm unable", "i am unable", "i cannot help",
    "that's outside", "that is outside", "i don't have enough",
    "i have no information", "not available in",
)


# ── Knowledge base (mtime-based cache) ───────────────────────────────────────

_kb_cache: Optional[dict] = None
_kb_path:  Optional[str]  = None
_kb_mtime: float           = 0.0


def _find_kb_path() -> str:
    candidates = [
        os.path.join(os.path.dirname(__file__), "data", "reglamento.json"),
        os.path.join(os.path.dirname(Config.DB_PATH), "reglamento.json"),
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    raise FileNotFoundError("reglamento.json not found")


def _load_kb() -> dict:
    """
    Load hotel regulations JSON. Reloads automatically whenever the file is
    modified on disk — no server restart required after editing reglamento.json.
    """
    global _kb_cache, _kb_path, _kb_mtime

    if _kb_path is None:
        _kb_path = _find_kb_path()

    try:
        mtime = os.path.getmtime(_kb_path)
    except OSError:
        mtime = 0.0

    if _kb_cache is None or mtime != _kb_mtime:
        with open(_kb_path, "r", encoding="utf-8") as f:
            _kb_cache = json.load(f)
        _kb_mtime = mtime
        logger.debug("[Agent] Knowledge base loaded from %s", _kb_path)

    return _kb_cache


def _build_context(kb: dict) -> str:
    """Build a plain-text context string from the knowledge base for Ollama."""
    hotel = kb.get("hotel", {})
    lines = [
        f"Hotel: {hotel.get('name', 'the hotel')}",
        f"Address: {hotel.get('address', '')}",
        f"Phone: {hotel.get('phone', '')}",
        f"WiFi password: {hotel.get('wifi_password', '')}",
        "",
    ]
    for p in kb.get("policies", []):
        lines.append(f"- {p['topic'].title()}: {p['answer']}")
    return "\n".join(lines)


# ── Rule-based matching ───────────────────────────────────────────────────────

def _rule_match(text: str, policies: list) -> tuple[Optional[str], float]:
    """
    Match guest text against policy keywords using whole-word regex.

    Returns (answer, confidence) where confidence ∈ [0, 1].
    Scoring: fraction of keywords that match, boosted when multiple
    keywords from the same policy hit (encourages specific matches).
    """
    text_lower = text.lower()
    best_answer: Optional[str] = None
    best_score: float = 0.0

    for policy in policies:
        keywords = policy.get("keywords", [])
        if not keywords:
            continue

        matched = sum(
            1 for kw in keywords
            if re.search(r"\b" + re.escape(kw.lower()) + r"\b", text_lower)
        )
        if matched == 0:
            continue

        # Normalise: matched / total, but reward having ≥2 hits
        score = matched / len(keywords)
        if matched >= 2:
            score = min(score * 1.5, 1.0)   # bonus for multiple hits

        if score > best_score:
            best_score = score
            best_answer = policy["answer"]

    return best_answer, best_score


# ── Ollama LLM ───────────────────────────────────────────────────────────────

def _ollama_answer(user_message: str, context: str) -> Optional[str]:
    """
    Query the local Ollama LLM. Returns None if unavailable or too slow.
    """
    hotel_name = context.split("\n")[0].replace("Hotel: ", "").strip() if context else "the hotel"
    prompt = (
        f"You are a concise, friendly hotel assistant for {hotel_name}. "
        "Answer the guest's question using ONLY the hotel "
        "information provided below. If the answer is not in the information, "
        "say exactly: 'I don't have that information.'\n\n"
        f"HOTEL INFORMATION:\n{context}\n\n"
        f"GUEST: {user_message}\n"
        "ASSISTANT:"
    )
    try:
        resp = requests.post(
            Config.OLLAMA_URL,
            json={"model": Config.OLLAMA_MODEL, "prompt": prompt, "stream": False},
            timeout=Config.OLLAMA_TIMEOUT,
        )
        if resp.status_code == 200:
            return resp.json().get("response", "").strip() or None
    except requests.RequestException as exc:
        logger.debug("[Agent] Ollama unavailable: %s", exc)
    return None


def _is_uncertain(response: Optional[str]) -> bool:
    """Return True if the response signals the model doesn't know."""
    if not response:
        return True
    low = response.lower()
    return any(phrase in low for phrase in _UNCERTAINTY_PHRASES)


# ── Public API ────────────────────────────────────────────────────────────────

def answer(user_message: str) -> dict:
    """
    Process a guest message and return a response dict:

        {
            "message":     str,
            "source":      "rules" | "ollama" | "fallback",
            "needs_human": bool,
        }
    """
    user_message = user_message.strip()
    if not user_message:
        return {"message": FALLBACK_MSG, "source": "fallback", "needs_human": True}

    try:
        kb = _load_kb()
    except FileNotFoundError:
        logger.error("[Agent] reglamento.json not found — falling back to human.")
        return {"message": FALLBACK_MSG, "source": "fallback", "needs_human": True}

    policies = kb.get("policies", [])
    threshold = Config.AGENT_RULE_THRESHOLD

    # ── 1. Rule-based ──────────────────────────────────────────────
    rule_answer, score = _rule_match(user_message, policies)
    if rule_answer and score >= threshold:
        logger.debug("[Agent] Rule match (score=%.2f): %.60s", score, rule_answer)
        return {"message": rule_answer, "source": "rules", "needs_human": False}

    # ── 2. Ollama LLM ──────────────────────────────────────────────
    context = _build_context(kb)
    llm_response = _ollama_answer(user_message, context)
    if llm_response and not _is_uncertain(llm_response):
        logger.debug("[Agent] Ollama answered: %.60s", llm_response)
        return {"message": llm_response, "source": "ollama", "needs_human": False}

    # ── 3. Human fallback ──────────────────────────────────────────
    logger.info("[Agent] Fallback triggered for: %.80s", user_message)
    return {"message": FALLBACK_MSG, "source": "fallback", "needs_human": True}


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    tests = [
        "What time is check-out?",
        "Is there parking nearby?",
        "What's the WiFi password?",
        "Can I smoke in the room?",
        "Tell me about the weather in Malta",
        "checking out tomorrow, any tips?",
    ]
    tests = [
        "What time is check-out?",
        "Is there parking nearby?",
        "What's the WiFi password?",
        "Can I smoke in the room?",
        "Tell me about the weather here",
        "checking out tomorrow, any tips?",
    ]
    for q in tests:
        r = answer(q)
        print(f"\nQ: {q}")
        print(f"A [{r['source']}]: {r['message'][:120]}")
        print(f"   needs_human={r['needs_human']}")
