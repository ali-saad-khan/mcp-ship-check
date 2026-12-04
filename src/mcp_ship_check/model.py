"""Result and report types."""
from __future__ import annotations

from dataclasses import dataclass, field

STATUSES = ("pass", "warn", "fail", "info", "skip")


@dataclass
class Result:
    id: str
    title: str
    status: str            # pass | warn | fail | info | skip
    detail: str = ""
    fix: str = ""
    weight: int = 1

    def as_dict(self) -> dict:
        return {"id": self.id, "title": self.title, "status": self.status,
                "detail": self.detail, "fix": self.fix, "weight": self.weight}


@dataclass
class Report:
    path: str
    results: list[Result] = field(default_factory=list)

    @property
    def score(self) -> int:
        """0-100. pass=1, warn=0.5, fail=0, weighted; info and skip are not scored."""
        got = total = 0.0
        for r in self.results:
            if r.status in ("info", "skip"):
                continue
            total += r.weight
            got += r.weight * {"pass": 1.0, "warn": 0.5}.get(r.status, 0.0)
        return round(100 * got / total) if total else 0

    @property
    def grade(self) -> str:
        s = self.score
        return "A" if s >= 90 else "B" if s >= 75 else "C" if s >= 60 else "D"

    def count(self, status: str) -> int:
        return sum(1 for r in self.results if r.status == status)

    def exit_code(self, strict: bool = False) -> int:
        if self.count("fail"):
            return 1
        return 1 if strict and self.count("warn") else 0

    def as_dict(self) -> dict:
        return {"path": self.path, "score": self.score, "grade": self.grade,
                "counts": {s: self.count(s) for s in ("pass", "warn", "fail", "info", "skip")},
                "results": [r.as_dict() for r in self.results]}
