import sqlite3
from dataclasses import dataclass


@dataclass
class ReActStep:
    thought: str
    action: str
    observation: str


class ShortTermMemory:
    """Volatile in-session ReAct (Thought-Action-Observation) trace."""

    def __init__(self) -> None:
        self._trace: list[ReActStep] = []

    def add_step(self, thought: str, action: str, observation: str) -> None:
        self._trace.append(ReActStep(thought=thought, action=action, observation=observation))

    def get_trace(self) -> list[ReActStep]:
        return list(self._trace)

    def clear(self) -> None:
        self._trace = []


class LongTermMemory:
    """Persistent memory backed by SQLite — report state, audit history."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def get_report(self, ref_id: str) -> "sqlite3.Row | None":
        from db.database import get_report_by_ref
        return get_report_by_ref(self._conn, ref_id)

    def list_reports(self, status_filter=None, type_filter=None) -> "list[sqlite3.Row]":
        from db.database import list_reports
        return list_reports(self._conn, status_filter=status_filter, type_filter=type_filter)

    def get_audit_trail(self, ref_id: str) -> "list[sqlite3.Row]":
        from services.audit import get_audit_trail
        return get_audit_trail(self._conn, ref_id)
