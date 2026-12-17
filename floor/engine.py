"""Synthetic adaptive intraday practice engine; generated prices only."""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field
from statistics import median

BAR_COUNT = 78  # 6.5 simulated hours, five-minute bars
TRADE_HORIZON = 6


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


@dataclass
class LearningProfile:
    """Per-player learning state carried from one round to the next."""

    rounds: int = 0
    early_fakeout_entries: int = 0
    chase_entries: int = 0
    countertrend_entries: int = 0
    disciplined_entries: int = 0
    waits: int = 0
    protected_waits: int = 0
    simulated_losses: int = 0
    discipline_points: int = 0
    entry_bars: list[int] = field(default_factory=list)
    action_counts: dict[str, int] = field(default_factory=lambda: {"long": 0, "short": 0})
    history: list[dict] = field(default_factory=list)

    def focus(self) -> str:
        recent = self.history[-8:]
        recent_counts = {
            "early fakeout entries": sum(
                x.get("classification") == "fakeout-zone entry" for x in recent
            ),
            "chasing an extended move": sum(
                x.get("classification") == "chased extended move" for x in recent
            ),
            "unconfirmed countertrend entries": sum(
                x.get("classification") == "unconfirmed countertrend entry" for x in recent
            ),
        }
        lifetime = {
            "early fakeout entries": self.early_fakeout_entries,
            "chasing an extended move": self.chase_entries,
            "unconfirmed countertrend entries": self.countertrend_entries,
        }
        # Recent behaviour gets more weight, so old mistakes do not define the player forever.
        weighted = {key: lifetime[key] + 2 * recent_counts[key] for key in lifetime}
        label, count = max(weighted.items(), key=lambda item: item[1])
        return label if count else "opening fakeout awareness"

    def preferred_action(self) -> str | None:
        if not any(self.action_counts.values()):
            return None
        return max(self.action_counts, key=self.action_counts.get)

    def typical_entry_bar(self) -> int | None:
        return int(median(self.entry_bars[-12:])) if self.entry_bars else None

    @property
    def level(self) -> int:
        return 1 + self.rounds // 3

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict | None) -> LearningProfile:
        allowed = {key for key in cls.__dataclass_fields__}
        clean = {key: value for key, value in (data or {}).items() if key in allowed}
        profile = cls(**clean)
        profile.history = profile.history[-30:]
        profile.entry_bars = profile.entry_bars[-30:]
        profile.action_counts = {
            "long": int(profile.action_counts.get("long", 0)),
            "short": int(profile.action_counts.get("short", 0)),
        }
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
    decision_points: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


class IntradayEngine:
    """Create adversarial-but-explainable sessions and learn from each decision."""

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
        offsets = {
            "early fakeout entries": -5,
            "chasing an extended move": 6,
            "unconfirmed countertrend entries": 1,
            "opening fakeout awareness": 0,
        }
        intensity = min(6, repetition)
        retargeting = -intensity if focus == "early fakeout entries" else intensity
        baseline = 35 + offsets[focus] + rng.randint(-4, 4) + retargeting
        habitual_bar = self.profile.typical_entry_bar()
        # Place the next deceptive impulse near the player's usual decision time.
        if habitual_bar is not None:
            baseline = round(0.65 * habitual_bar + 0.35 * baseline)
        trap_start = _clamp(baseline, 20, 50)
        trap_end = trap_start + 3

        # Reuse the player's most common side as bait; otherwise choose a fresh direction.
        preferred = self.profile.preferred_action()
        direction = (
            "up" if preferred == "long" else "down"
        ) if preferred else rng.choice(["up", "down"])
        sign = 1 if direction == "up" else -1
        volatility = rng.uniform(0.075, 0.16)
        closes = [100.0]

        for bar in range(1, BAR_COUNT):
            if bar < trap_start - 5:
                delta = sign * 0.018 + rng.gauss(0, volatility * 0.45)
            elif trap_start - 5 <= bar <= trap_end:
                # The move accelerates in the direction the player is primed to trust.
                delta = sign * (0.13 + rng.random() * 0.08) + rng.gauss(0, volatility * 0.32)
            elif trap_end < bar <= trap_end + 6:
                # Reversal exposes the cost of treating momentum as confirmation.
                delta = -sign * (0.12 + rng.random() * 0.055) + rng.gauss(0, volatility * 0.32)
            else:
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
        in_fakeout = session.trap_start <= bar <= session.trap_end
        decision_points = 0

        if action == "wait":
            self.profile.waits += 1
            if in_fakeout:
                classification = "protected capital"
                lesson = (
                    "You stayed out while the convincing impulse was inside its reversal window. "
                    "That is a good process decision: wait for a completed close, retest, "
                    "and a clear invalidation level."
                )
                decision_points = 2
                self.profile.protected_waits += 1
            else:
                classification = "stood aside"
                lesson = (
                    "No-trade is valid, but review whether the setup was genuinely unclear "
                    "or whether "
                    "fear kept you out. Define confirmation and invalidation before the "
                    "next decision."
                )
                decision_points = 1
            self.profile.discipline_points += decision_points
            result = Debrief(
                action=action, entry_bar=None, reference_price=round(entry, 3),
                future_price=round(future, 3), pnl_points=0.0,
                classification=classification, focus="patience", lesson=lesson,
                in_fakeout=in_fakeout, exit_bar=exit_bar,
                setup_direction=session.setup_direction, trap_start=session.trap_start,
                trap_end=session.trap_end, decision_points=decision_points,
            )
        else:
            self.profile.entry_bars.append(bar)
            self.profile.entry_bars = self.profile.entry_bars[-30:]
            self.profile.action_counts[action] = self.profile.action_counts.get(action, 0) + 1
            direction_matches = (action == "long" and session.setup_direction == "up") or (
                action == "short" and session.setup_direction == "down"
            )
            extended = abs(entry - session.setup_anchor) >= 0.50
            if in_fakeout:
                classification = "fakeout-zone entry"
                self.profile.early_fakeout_entries += 1
                lesson = (
                    "The tape accelerated in the direction you chose, but the impulse was "
                    "the trap. "
                    "Do not equate speed with confirmation: wait for a completed-bar close "
                    "and a retest."
                )
                decision_points = -2
            elif extended:
                classification = "chased extended move"
                self.profile.chase_entries += 1
                lesson = (
                    "You entered after price had travelled too far from its setup anchor. "
                    "Wait for a pullback to a defined level or accept that the move has "
                    "gone without you."
                )
                decision_points = -1
            elif not direction_matches:
                classification = "unconfirmed countertrend entry"
                self.profile.countertrend_entries += 1
                lesson = (
                    "You opposed the session context without confirmation. State what price "
                    "evidence "
                    "would invalidate the prevailing direction before attempting a "
                    "countertrend trade."
                )
                decision_points = -1
            else:
                classification = "planned-direction entry"
                self.profile.disciplined_entries += 1
                lesson = (
                    "Your entry was aligned with the session context and outside the "
                    "designed trap. "
                    "Keep the same process: define risk first and never grade a decision "
                    "by P/L alone."
                )
                decision_points = 2

            signed_change = future - entry
            pnl = signed_change if action == "long" else -signed_change
            if pnl < 0:
                self.profile.simulated_losses += 1
            self.profile.discipline_points += decision_points
            result = Debrief(
                action=action, entry_bar=bar, reference_price=round(entry, 3),
                future_price=round(future, 3), pnl_points=round(pnl, 3),
                classification=classification, focus=classification, lesson=lesson,
                in_fakeout=in_fakeout, exit_bar=exit_bar,
                setup_direction=session.setup_direction, trap_start=session.trap_start,
                trap_end=session.trap_end, decision_points=decision_points,
            )

        self.profile.rounds += 1
        self.profile.history.append({
            "seed": session.seed, "action": action, "bar": bar,
            "classification": result.classification, "pnl_points": result.pnl_points,
            "decision_points": result.decision_points,
        })
        self.profile.history = self.profile.history[-30:]
        return result


__all__ = [
    "BAR_COUNT",
    "TRADE_HORIZON",
    "Debrief",
    "IntradayEngine",
    "LearningProfile",
    "MarketSession",
]
