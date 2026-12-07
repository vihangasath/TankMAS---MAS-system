"""In-process message bus: FIFO mailboxes, deterministic delivery (docs/05 §5.4)."""
from __future__ import annotations

from collections import defaultdict

from .acl import AclMessage
from .logger import MessageLogger


class InProcBus:
    def __init__(self, logger: MessageLogger | None = None):
        self.mail: dict[str, list[AclMessage]] = defaultdict(list)
        self.directory: set[str] = set()
        self.down: set[str] = set()
        self.logger = logger
        self.seq = 0
        self.counts: dict[str, int] = defaultdict(int)
        self.history: list[AclMessage] = []

    def register(self, agent_id: str) -> None:
        self.directory.add(agent_id)

    def send(self, m: AclMessage) -> None:
        self.seq += 1
        m = m.model_copy(update={"seq": self.seq})
        recv = sorted(a for a in self.directory if a != m.sender) if m.receivers == ["*"] else m.receivers
        dropped = [r for r in recv if r in self.down or r not in self.directory]
        if self.logger:
            self.logger.log(m, recv, dropped)
        self.counts[m.protocol] += 1
        self.history.append(m)
        for r in recv:
            if r not in dropped:
                self.mail[r].append(m)

    def send_all(self, msgs) -> None:
        for m in msgs:
            self.send(m)

    def pending(self) -> bool:
        return any(self.mail[a] for a in self.mail)

    def take(self, agent_id: str) -> list[AclMessage]:
        msgs = sorted(self.mail[agent_id], key=lambda m: (m.sender, m.conversation_id, m.seq))
        self.mail[agent_id] = []
        return msgs
