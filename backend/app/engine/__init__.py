"""Движок расписания: чистые функции без базы данных и сети.

Правила описаны в docs/01-analysis.md (раздел 5) и docs/02-architecture.md (раздел 5).
"""

from .core import (
    suggest_substitute,
    Adjustment,
    DateFact,
    Engine,
    EngineResult,
    PlannedSeat,
    Rules,
    SlotFact,
    StudentInfo,
)

__all__ = [
    "Adjustment",
    "DateFact",
    "Engine",
    "EngineResult",
    "PlannedSeat",
    "Rules",
    "SlotFact",
    "StudentInfo",
]
