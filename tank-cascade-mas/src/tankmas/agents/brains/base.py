"""Shared brain plumbing: context object (no transport imports — golden rule 1)."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ...config import Bundle
from ...messaging.acl import Brain  # re-export

__all__ = ["AgentContext", "Brain"]


@dataclass
class AgentContext:
    agent_id: str
    bundle: Bundle
    rng: np.random.Generator
    flags: dict = field(default_factory=lambda: {"cnp": True, "warn": True})
    join_tick: int | None = None   # None = founding member
