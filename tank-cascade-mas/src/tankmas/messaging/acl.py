"""FIPA-ACL inspired message model (docs/04 §4.1)."""
from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

from ..domain.ontology import ONTOLOGY


class Performative(StrEnum):
    INFORM = "inform"
    REQUEST = "request"
    QUERY_IF = "query-if"
    CFP = "cfp"
    PROPOSE = "propose"
    ACCEPT_PROPOSAL = "accept-proposal"
    REJECT_PROPOSAL = "reject-proposal"
    AGREE = "agree"
    REFUSE = "refuse"
    FAILURE = "failure"
    CONFIRM = "confirm"
    CANCEL = "cancel"


PROTOCOLS = (
    "state-publish", "kanna-planning", "rotation-issue", "contract-net-transfer",
    "spill-warning", "drought", "presence",
)


class AclMessage(BaseModel):
    performative: Performative
    sender: str
    receivers: list[str]
    protocol: str
    conversation_id: str
    reply_with: str | None = None
    in_reply_to: str | None = None
    ontology: str = ONTOLOGY
    language: str = "json"
    content: dict = Field(default_factory=dict)
    tick: int = 0
    seq: int = 0


class Brain:
    """Base class for pure agent brains (no network / SPADE imports)."""

    agent_id: str = ""

    def __init__(self, agent_id: str):
        self.agent_id = agent_id
        self._n = 0
        self.tick = 0

    def msg(self, perf: Performative, to, protocol: str, content: dict | None = None, *,
            conv: str | None = None, in_reply_to: str | None = None) -> AclMessage:
        self._n += 1
        receivers = [to] if isinstance(to, str) else list(to)
        return AclMessage(
            performative=perf, sender=self.agent_id, receivers=receivers, protocol=protocol,
            conversation_id=conv or f"{protocol}:{self.agent_id}:{self.tick}:{self._n}",
            reply_with=f"{self.agent_id}#{self._n}", in_reply_to=in_reply_to,
            content=content or {}, tick=self.tick,
        )

    # --- Brain interface (docs/03) ---
    def on_start(self, ctx) -> list[AclMessage]:
        return []

    def on_percept(self, tick: int, percept) -> list[AclMessage]:
        self.tick = tick
        return []

    def on_message(self, tick: int, m: AclMessage) -> list[AclMessage]:
        self.tick = tick
        return []

    def on_tick_end(self, tick: int) -> list:
        return []

    def on_resume(self, tick: int) -> None:  # after an agent crash
        pass

    def flush_msgs(self) -> list[AclMessage]:
        """Messages produced while acting at end of tick (sent at the start of the next tick)."""
        return []

    def snapshot(self) -> dict:
        return {}
