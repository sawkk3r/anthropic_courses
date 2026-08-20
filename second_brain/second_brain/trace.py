"""Runtime trace layer — enriches graph with usage signals."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from second_brain.graph import KnowledgeGraph


@dataclass
class TraceSession:
    session_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    accessed_notes: list[str] = field(default_factory=list)
    started_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class TraceManager:
    def __init__(self, graph: KnowledgeGraph):
        self.graph = graph
        self._sessions: dict[str, TraceSession] = {}

    def start_session(self) -> TraceSession:
        session = TraceSession()
        self._sessions[session.session_id] = session
        return session

    def record_access(
        self, session_id: str, note_id: str, access_type: str = "read"
    ) -> None:
        self.graph.log_access(note_id, session_id, access_type)
        session = self._sessions.get(session_id)
        if session and session.accessed_notes:
            prev = session.accessed_notes[-1]
            if prev != note_id:
                self.graph.add_access_edge(prev, note_id, session_id)
        if session:
            session.accessed_notes.append(note_id)

    def get_co_accessed_notes(self, note_id: str, limit: int = 10) -> list[str]:
        return self.graph.get_co_accessed(note_id, limit=limit)

    def enrich_neighborhood_with_trace(
        self, note_id: str, base_neighborhood: dict
    ) -> dict:
        co_accessed = self.get_co_accessed_notes(note_id)
        return {
            **base_neighborhood,
            "co_accessed": co_accessed,
            "trace_hint": "Notes frequently read together in past sessions",
        }
