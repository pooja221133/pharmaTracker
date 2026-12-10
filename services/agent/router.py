import re
from enum import Enum


class RouteType(str, Enum):
    DIRECT = "direct"       # greetings / help
    RAG = "rag"             # historical / SOP knowledge queries
    INTAKE = "intake"       # new report submissions
    STATUS = "status"       # status transition requests


# Keyword sets for deterministic routing (order = priority)
_GREETING_TOKENS = {"hello", "hi", "hey", "help", "thanks", "thank", "bye", "goodbye", "howdy"}
_MAX_GREETING_TOKENS = 4

_INTAKE_PHRASES = [
    "new report", "submit report", "create report", "log report",
    "file report", "intake", "report adverse", "report quality",
    "submit new", "add report",
]

_STATUS_PHRASES = [
    "update status", "change status", "move status", "transition",
    "close report", "close ref", "in review", "mark as",
    "set status", "set to",
]

_REF_RE = re.compile(r"\bref-\d{4}-\d{4}\b", re.IGNORECASE)
_STATUS_VALUES = {"new", "in review", "closed"}


def route(query: str) -> RouteType:
    q = query.lower().strip()
    tokens = set(re.findall(r"\b\w+\b", q))

    # 1 — Greeting / direct
    if tokens & _GREETING_TOKENS and len(tokens) <= _MAX_GREETING_TOKENS:
        return RouteType.DIRECT

    # 2 — Intake
    for phrase in _INTAKE_PHRASES:
        if phrase in q:
            return RouteType.INTAKE

    # 3 — Status transition (explicit phrase OR ref_id present with a status value)
    for phrase in _STATUS_PHRASES:
        if phrase in q:
            return RouteType.STATUS
    if _REF_RE.search(q) and (tokens & _STATUS_VALUES):
        return RouteType.STATUS

    # 4 — Default: RAG knowledge query
    return RouteType.RAG
