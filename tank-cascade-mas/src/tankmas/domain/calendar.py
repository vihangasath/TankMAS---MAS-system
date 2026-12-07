"""Simulation calendar: tick 0 = start of planning window; 1 tick = 1 day."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

SEASON_START = {"MAHA": (10, 15), "YALA": (4, 15)}
SEASON_DAYS = {"MAHA": 150, "YALA": 130}


@dataclass(frozen=True)
class Calendar:
    kind: str
    year: int
    planning_window_days: int = 14
    season_days: int | None = None

    @property
    def season_len(self) -> int:
        return self.season_days or SEASON_DAYS[self.kind]

    @property
    def season_start_date(self) -> date:
        m, d = SEASON_START[self.kind]
        return date(self.year, m, d)

    @property
    def start_date(self) -> date:
        return self.season_start_date - timedelta(days=self.planning_window_days)

    @property
    def season_start_tick(self) -> int:
        return self.planning_window_days

    @property
    def end_tick(self) -> int:
        return self.season_start_tick + self.season_len

    @property
    def season_id(self) -> str:
        return f"{self.kind}-{self.year}"

    def date_of(self, tick: int) -> date:
        return self.start_date + timedelta(days=tick)

    def month_of(self, tick: int) -> int:
        return self.date_of(tick).month

    def season_day(self, tick: int) -> int:
        return tick - self.season_start_tick
