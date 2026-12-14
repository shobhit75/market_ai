"""Synthetic, adaptive intraday practice engine. No live prices or order routing."""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field

BAR_COUNT = 78  # one synthetic 6.5-hour session of five-minute bars
TRADE_HORIZON = 6


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


@dataclass
class LearningProfile:
    """Session-local behavior counters that focus later timing drills."""

    rounds: int = 0
    early_fakeout_entries: int = 0
    chase_entries: int = 0
    countertrend_entries: int = 0
    disciplined_entries: int = 0
    waits: int = 0
    simulated_losses: int = 0
    history: list[dict] = field(default_factory=list)

    def focus(self) -> str:
        counts = {
            "early fakeout entries": self.early_fakeout_entries,
            "chasing an extended move": self.chase_entries,
            "unconfirmed countertrend entries": self.countertrend_entries,
        }
        label, count = max(counts.items(), key=lambda item: item[1])
        return label if count else "opening fakeout awareness"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict | None) -> LearningProfile:
        allowed = {key for key in cls.__dataclass_fields__}
        clean = {key: value for key, value in (data or {}).items() if key in allowed}
        profile = cls(**clean)
        profile.history = profile.history[-20:]
        return profile


@dataclass
class MarketSession:
    seed: int
    closes: list[float]
    setup_direction: str
    setup_name: str
    trap_start: int
    trap_end: int
    setup_anchor: float
    volatility: float
    focus_at_start: str

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> MarketSession:
        return cls(**data)


@dataclass
class Debrief:
    action: str
    entry_bar: int | None
    reference_price: float
    future_price: float
    pnl_points: float
    classification: str
    focus: str
    lesson: str
    in_fakeout: bool
    exit_bar: int
    setup_direction: str
    trap_start: int
    trap_end: int

    def to_dict(self) -> dict:
        return asdict(self)


class IntradayEngine:
    """Build fixed-seed sessions and update a heuristic learning profile."""

    def __init__(self, profile: LearningProfile | None = None):
        self.profile = profile or LearningProfile()

    def generate_session(self, seed: int) -> MarketSession:
        rng = random.Random(seed)
        focus = self.profile.focus()
        repetition = max(
            self.profile.early_fakeout_entries,
            self.profile.chase_entries,
            self.profile.countertrend_entries,
        )
        # Repeated timing errors move the fakeout into an earlier decision window.
        offsets = {
            "early fakeout entries": -5,
            "chasing an extended move": 6,
            "unconfirmed countertrend entries": 1,
            "opening fakeout awareness": 0,
        }
        intensity = min(6, repetition)
        retargeting = -intensity if focus == "early fakeout entries" else intensity
        trap_start = _clamp(35 + offsets[focus] + rng.randint(-4, 4) + retargeting, 20, 50)
        trap_end = trap_start + 3
        direction = rng.choice(["up", "down"])
        sign = 1 if direction == "up" else -1
        volatility = rng.uniform(0.075, 0.16)
        closes = [100.0]

        for bar in range(1, BAR_COUNT):
            if bar < trap_start - 5:
                delta = sign * 0.018 + rng.gauss(0, volatility * 0.45)
            elif trap_start - 5 <= bar <= trap_end:
                # High-energy breakout that appears to confirm the setup.
                delta = sign * (0.13 + rng.random() * 0.08) + rng.gauss(0, volatility * 0.32)
            elif trap_end < bar <= trap_end + 6:
                # Fast reversal through the bait entry.
                delta = -sign * (0.12 + rng.random() * 0.055) + rng.gauss(0, volatility * 0.32)
            else:
                # Post-reversal discovery; trajectory is not a deterministic guarantee.
                delta = -sign * 0.012 + rng.gauss(0, volatility * 0.52)
            closes.append(max(1.0, closes[-1] + delta))

        return MarketSession(
            seed=seed,
            closes=closes,
            setup_direction=direction,
            setup_name=rng.choice(
                [
                    "opening-range breakout",
                    "VWAP reclaim/rejection",
                    "failed range break",
                    "trend pullback",
                ]
            ),
            trap_start=trap_start,
            trap_end=trap_end,
            setup_anchor=closes[max(0, trap_start - 6)],
            volatility=volatility,
            focus_at_start=focus,
        )

    def evaluate(self, session: MarketSession, action: str, bar: int) -> Debrief:
        if action not in {"long", "short", "wait"}:
            raise ValueError("action must be long, short, or wait")
        if not 0 <= bar < BAR_COUNT - TRADE_HORIZON:
            raise ValueError(
                "Advance the session before deciding; insufficient replay bars remain."
            )

        entry = session.closes[bar]
        exit_bar = bar + TRADE_HORIZON
        future = session.closes[exit_bar]
        self.profile.rounds += 1

        if action == "wait":
            self.profile.waits += 1
            result = Debrief(
                action=action,
                entry_bar=None,
                reference_price=round(entry, 3),
                future_price=round(future, 3),
                pnl_points=0.0,
                classification="stood aside",
                focus="patience",
                lesson=(
                    "No-trade is a valid decision. Define what evidence would confirm or "
                    "invalidate the setup before risking capital."
                ),
                in_fakeout=False,
                exit_bar=exit_bar,
                setup_direction=session.setup_direction,
                trap_start=session.trap_start,
                trap_end=session.trap_end,
            )
        else:
            in_fakeout = session.trap_start <= bar <= session.trap_end
            direction_matches = (action == "long" and session.setup_direction == "up") or (
                action == "short" and session.setup_direction == "down"
            )
            extended = abs(entry - session.setup_anchor) >= 0.50
            if in_fakeout:
                classification = "fakeout-zone entry"
                self.profile.early_fakeout_entries += 1
                lesson = (
                    "The breakout was intentionally made convincing, then reversed. Wait for a "
                    "completed-bar close and a retest; set an invalidation level before entry."
                )
            elif not direction_matches:
                classification = "unconfirmed countertrend entry"
                self.profile.countertrend_entries += 1
                lesson = (
                    "The position opposed the session setup without confirmation. Write down the "
                    "evidence that would change your directional view before acting."
                )
            elif extended:
                classification = "chased extended move"
                self.profile.chase_entries += 1
                lesson = (
                    "The move had already travelled away from its setup anchor. Avoid entering "
                    "after extension; wait for a pullback or pass."
                )
            else:
                classification = "planned-direction entry"
                self.profile.disciplined_entries += 1
                lesson = (
                    "The entry was outside the designed fakeout zone and aligned with the session "
                    "context. Review the plan and risk controls; a winning outcome alone does not "
                    "validate the process."
                )

            signed_change = future - entry
            pnl = signed_change if action == "long" else -signed_change
            if pnl < 0:
                self.profile.simulated_losses += 1
            result = Debrief(
                action=action,
                entry_bar=bar,
                reference_price=round(entry, 3),
                future_price=round(future, 3),
                pnl_points=round(pnl, 3),
                classification=classification,
                focus=classification,
                lesson=lesson,
                in_fakeout=in_fakeout,
                exit_bar=exit_bar,
                setup_direction=session.setup_direction,
                trap_start=session.trap_start,
                trap_end=session.trap_end,
            )

        self.profile.history.append(
            {
                "seed": session.seed,
                "action": action,
                "bar": bar,
                "classification": result.classification,
                "pnl_points": result.pnl_points,
            }
        )
        self.profile.history = self.profile.history[-20:]
        return result


__all__ = [
    "BAR_COUNT",
    "TRADE_HORIZON",
    "Debrief",
    "IntradayEngine",
    "LearningProfile",
    "MarketSession",
]
