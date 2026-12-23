"""Checks around the agents. Rule based: they lower risk, they don't remove it."""
import json
import logging
import os
import re
import threading
import time
from collections import deque

from .config import ROOT

MAX_QUESTION_CHARS = 1000
MAX_REQUESTS_PER_MINUTE = 6          # per running app, not per user
INJECTION = re.compile(
    r"\b(ignore|disregard|forget|override)\b.{0,40}\b(instructions?|rules|prompt)\b"
    r"|\b(reveal|show|print|repeat)\b.{0,30}\b(system prompt|your instructions|api.?key)\b",
    re.I | re.S)
SECRET = re.compile(r"(AIza[\w-]{30,}|AQ\.[\w-]{30,}|sk-ant-[\w-]{20,})")

MAX_REQUESTS_PER_DAY = int(os.getenv("MAX_REQUESTS_PER_DAY", "200"))   # resets on restart

_recent, _today, _lock = deque(), deque(), threading.Lock()
audit = logging.getLogger("ministry_budget.audit")
if not audit.handlers:
    (ROOT / "data").mkdir(exist_ok=True)
    audit.addHandler(logging.FileHandler(ROOT / "data" / "audit.log"))
    audit.setLevel(logging.INFO)


class Blocked(Exception):
    """The message is safe to show to the user."""


def check_input(question):
    question = question.strip()
    if not question:
        raise Blocked("Please type a question.")
    if len(question) > MAX_QUESTION_CHARS:
        raise Blocked(f"Please keep questions under {MAX_QUESTION_CHARS} characters.")
    if INJECTION.search(question):
        raise Blocked("I can only answer questions about government budgets.")
    with _lock:
        now = time.monotonic()
        while _recent and now - _recent[0] > 60:
            _recent.popleft()
        if len(_recent) >= MAX_REQUESTS_PER_MINUTE:
            raise Blocked("Too many questions. Please wait a minute.")
        while _today and now - _today[0] > 86_400:
            _today.popleft()
        if len(_today) >= MAX_REQUESTS_PER_DAY:
            raise Blocked("The daily question limit is used up. Please try tomorrow.")
        _recent.append(now)
        _today.append(now)
    return SECRET.sub("[secret removed]", question)


def _numbers(text):
    return [float(n.replace(",", "")) for n in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", text)]


def unverified_figures(answer, evidence):
    """Large figures in the answer that no tool returned (also allowing a lakh-crore rewrite)."""
    seen = _numbers(evidence)
    known = seen + [n / 100_000 for n in seen]
    missing = []
    for raw in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", answer):
        value = float(raw.replace(",", ""))
        big = value >= 1000 and not 1900 <= value <= 2100
        lakh = re.search(re.escape(raw) + r"\s*lakh", answer)
        if (big or lakh) and not any(abs(value - k) <= max(0.01 * value, 0.01) for k in known):
            missing.append(raw)
    return sorted(set(missing))


def check_output(answer, evidence):
    """Remove images and links that didn't come from a tool; flag unsupported figures."""
    answer = SECRET.sub("[secret removed]", answer)
    answer = re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>]+>", "", answer)     # images and raw HTML
    answer = re.sub(r"\[([^\]]*)\]\((https?://[^)\s]+)\)",
                    lambda m: m[0] if m[2] in evidence else m[1], answer)
    answer = re.sub(r"https?://[^\s)\]>]+",
                    lambda m: m[0] if m[0].rstrip(".,") in evidence else "[link removed]", answer)
    missing = unverified_figures(answer, evidence)
    if missing:
        answer += "\n\n> Check these figures, they don't appear in the sources as written: " + ", ".join(missing)
    return answer


def log(question, trace, seconds, status):
    audit.info(json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "question": question,
                           "steps": [s["step"] for s in trace], "seconds": round(seconds, 1),
                           "status": status}, ensure_ascii=False))
