"""The QA agent's memory: which flows break, which bugs come back, and what to test first."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, asdict
from datetime import date
from pathlib import Path

RECENT_DAYS = 30          # a failure inside this window counts more
RECURRING_AT = 2          # a bug seen this often is "recurring"


@dataclass
class Flow:
    name: str
    runs: int = 0
    failures: int = 0
    last_failure: str | None = None
    risk: str = "unknown"

    def failure_rate(self) -> float:
        # Laplace smoothing: a flow that failed 1 of 1 runs is not "certain to fail".
        return (self.failures + 1) / (self.runs + 2)


@dataclass
class Bug:
    signature: str
    seen: int = 1
    flows: list[str] = field(default_factory=list)
    last_seen: str | None = None


@dataclass
class Memory:
    app: str
    flows: list[Flow] = field(default_factory=list)
    recurring_bugs: list[Bug] = field(default_factory=list)
    roles: list[str] = field(default_factory=list)

    # ------------------------------------------------------------ persistence

    @classmethod
    def load(cls, path: Path, app: str = "app") -> "Memory":
        if not path.exists():
            return cls(app=app)
        data = json.loads(path.read_text())
        return cls(
            app=data.get("app", app),
            flows=[Flow(**f) for f in data.get("flows", [])],
            recurring_bugs=[Bug(**b) for b in data.get("recurring_bugs", [])],
            roles=data.get("roles", []),
        )

    def save(self, path: Path) -> None:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2))
        tmp.replace(path)

    # ------------------------------------------------------------ planning

    def flow(self, name: str) -> Flow:
        for f in self.flows:
            if f.name == name:
                return f
        f = Flow(name=name)
        self.flows.append(f)
        return f

    def score(self, flow: Flow, today: date) -> float:
        """Higher means test sooner. Blends failure rate, recency and recurring bugs."""
        score = flow.failure_rate()
        if flow.last_failure:
            age = (today - date.fromisoformat(flow.last_failure)).days
            if age <= RECENT_DAYS:
                score += 0.5 * (1 - age / RECENT_DAYS)
        score += 0.15 * sum(1 for b in self.recurring_bugs if flow.name in b.flows and b.seen >= RECURRING_AT)
        if flow.runs == 0:
            score += 0.3   # never tested: worth a look
        return round(score, 4)

    def plan(self, candidates: list[str], today: date | None = None) -> list[tuple[str, float]]:
        """Order the flows to explore, riskiest first."""
        today = today or date.today()
        ranked = [(name, self.score(self.flow(name), today)) for name in candidates]
        return sorted(ranked, key=lambda pair: (-pair[1], pair[0]))

    # ------------------------------------------------------------ learning

    def record(self, flow_name: str, ok: bool, today: date | None = None, bug: str | None = None) -> None:
        """Update memory after a flow was explored."""
        today = today or date.today()
        flow = self.flow(flow_name)
        flow.runs += 1
        if not ok:
            flow.failures += 1
            flow.last_failure = today.isoformat()
            if bug:
                self._remember_bug(bug, flow_name, today)
        flow.risk = level(self.score(flow, today))

    def _remember_bug(self, description: str, flow_name: str, today: date) -> None:
        sig = signature(description)
        for b in self.recurring_bugs:
            if signature(b.signature) == sig:
                b.seen += 1
                b.last_seen = today.isoformat()
                if flow_name not in b.flows:
                    b.flows.append(flow_name)
                return
        self.recurring_bugs.append(Bug(signature=description.strip(), flows=[flow_name], last_seen=today.isoformat()))


def signature(text: str) -> str:
    """Normalise a bug description so the same bug matches across runs (ids, numbers, case)."""
    text = text.lower()
    text = re.sub(r"\b[0-9a-f]{8,}\b", "<id>", text)
    text = re.sub(r"\d+(\.\d+)?", "<n>", text)
    text = re.sub(r"[^a-z<>\s]", " ", text)
    return " ".join(text.split())


def level(score: float) -> str:
    return "high" if score >= 0.6 else "medium" if score >= 0.3 else "low"
