"""JSONL message log — every send is recorded (golden rule 7)."""
from __future__ import annotations

import json
from pathlib import Path

from .acl import AclMessage


class MessageLogger:
    def __init__(self, path: Path | None):
        self.path = path
        self.rows: list[dict] = []

    def log(self, m: AclMessage, receivers: list[str], dropped: list[str]) -> None:
        row = m.model_dump(mode="json")
        row["receivers_resolved"] = receivers if m.receivers == ["*"] else m.receivers
        if dropped:
            row["dropped"] = dropped
        self.rows.append(row)

    def flush(self) -> None:
        if self.path:
            with open(self.path, "w") as f:
                for r in self.rows:
                    f.write(json.dumps(r, sort_keys=True) + "\n")
