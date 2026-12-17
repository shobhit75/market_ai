"""Accelerated adaptive intraday drill; lead scraper remains the home screen."""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import altair as alt
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from floor.engine import BAR_COUNT, IntradayEngine, LearningProfile  # noqa: E402

st.set_page_config(page_title="Adaptive Intraday Lab", page_icon="📉", layout="wide")
st.title("Adaptive intraday trading-floor trainer")
st.caption(
    "One synthetic trading day, accelerated. The tape learns your timing habits and changes "
    "the next round to challenge the moment you usually enter."
)
st.warning(
    "Paper-trading practice only: generated prices, no live market feed, brokerage, real orders, "
    "or financial advice. P/L is measured in synthetic index points."
)

if "floor_profile" not in st.session_state:
    st.session_state.floor_profile = LearningProfile()
if "floor_seed" not in st.session_state:
    st.session_state.floor_seed = random.SystemRandom().randrange(1, 2**31)
if "floor_session" not in st.session_state:
    st.session_state.floor_session = None
if "floor_bar" not in st.session_state:
    st.session_state.floor_bar = 12
if "floor_debrief" not in st.session_state:
    st.session_state.floor_debrief = None

profile: LearningProfile = st.session_state.floor_profile
engine = IntradayEngine(profile)

with st.sidebar:
    st.subheader("Your learning curve")
    st.metric("Training level", profile.level)
    st.metric("Rounds completed", profile.rounds)
    st.metric("Decision-quality points", profile.discipline_points)
    st.metric("Protected no-trade decisions", profile.protected_waits)
    st.metric("Mistakes to work on", profile.focus())
    st.caption(
        "Your recent entry time and preferred side shape the next round's bait. "
        "The profile carries between rounds in this open app session."
    )
    if profile.history:
        st.download_button(
            "Export learning profile",
            data=json.dumps(profile.to_dict(), indent=2),
            file_name="intraday-learning-profile.json",
            mime="application/json",
            use_container_width=True,
        )
    uploaded_profile = st.file_uploader("Restore a saved profile", type=["json"])
    if uploaded_profile is not None and st.button("Load saved profile", use_container_width=True):
        try:
            restored = LearningProfile.from_dict(json.loads(uploaded_profile.getvalue()))
            st.session_state.floor_profile = restored
            st.session_state.floor_session = None
            st.session_state.floor_debrief = None
            st.session_state.floor_bar = 12
            st.success("Learning profile loaded.")
            st.rerun()
        except (ValueError, TypeError, KeyError) as exc:
            st.error(f"Profile could not be loaded: {exc}")
    if st.button("Reset learning profile", use_container_width=True):
        st.session_state.floor_profile = LearningProfile()
        st.session_state.floor_session = None
        st.session_state.floor_bar = 12
        st.session_state.floor_debrief = None
        st.rerun()

if st.session_state.floor_session is None:
    st.subheader("A full session compressed into a few minutes")
    st.write(
        "Each round represents 6.5 simulated market hours (78 five-minute bars). "
        "Accelerate the day, read the changing tape, then choose paper long, paper short, "
        "or no trade. Some moves are deliberately persuasive before reversing."
    )
    st.markdown(
        "**The learning loop:** your decision → timing diagnosis → points and lesson → "
        "the next round moves its deceptive impulse toward your habitual entry time and "
        "uses your most common side as bait."
    )
    if st.button("Start intraday round", type="primary", use_container_width=True):
        st.session_state.floor_seed += 1
        st.session_state.floor_session = engine.generate_session(st.session_state.floor_seed)
        st.session_state.floor_bar = 12
        st.session_state.floor_debrief = None
        st.rerun()
else:
    session = st.session_state.floor_session
    bar = min(st.session_state.floor_bar, BAR_COUNT - 1)
    result = st.session_state.floor_debrief
    visible_end = result.exit_bar + 1 if result else bar + 1
    visible = session.closes[:visible_end]
    left, right = st.columns([3, 1])
    with left:
        st.markdown(
            f"**Round {profile.rounds + (1 if result is None else 0)}** · "
            f"**Elapsed:** {min(visible_end * 5, 390)} / 390 simulated minutes"
        )
        spread = max(visible) - min(visible)
        padding = max(spread * 0.12, session.volatility * 0.4)
        chart_data = alt.Data(
            values=[{"bar": index + 1, "price": price} for index, price in enumerate(visible)]
        )
        price_chart = (
            alt.Chart(chart_data)
            .mark_line(color="#2563eb", strokeWidth=2.5)
            .encode(
                x=alt.X("bar:Q", axis=alt.Axis(title="Five-minute bar", tickMinStep=5)),
                y=alt.Y(
                    "price:Q",
                    scale=alt.Scale(
                        domain=[min(visible) - padding, max(visible) + padding], nice=False
                    ),
                    axis=alt.Axis(title="Synthetic index points", format=".2f"),
                ),
                tooltip=[
                    alt.Tooltip("bar:Q", title="Bar"),
                    alt.Tooltip("price:Q", format=".3f"),
                ],
            )
            .properties(height=350)
        )
        st.altair_chart(price_chart, use_container_width=True)
    with right:
        st.metric("Bars revealed", f"{visible_end} / {BAR_COUNT}")
        st.metric("Move since open", f"{visible[-1] - visible[0]:+.2f} pts")
        last_move = visible[-1] - visible[max(0, len(visible) - 4)]
        st.metric("Last 15-minute move", f"{last_move:+.2f} pts")
        st.caption(f"Synthetic volatility: {session.volatility:.3f} point/bar")

    if result is None:
        st.subheader("Read the tape — then make one decision")
        if len(visible) >= 4:
            if last_move > 0.18:
                st.info(
                    "Market desk chatter: upside momentum is accelerating. Breakout traders "
                    "may feel pressure to join before the move gets away."
                )
            elif last_move < -0.18:
                st.info(
                    "Market desk chatter: downside momentum is accelerating. Short sellers "
                    "may feel pressure to join before the move gets away."
                )
            else:
                st.info(
                    "Market desk chatter: the tape is still undecided. A clean setup may need "
                    "more evidence before a position is justified."
                )
        st.caption(
            "The commentary is intentionally persuasive, not a signal. Check whether the move "
            "is confirmed, already extended, or approaching a reversal-prone moment."
        )
        speed = st.select_slider(
            "Accelerate the trading day",
            options=[1, 3, 6, 12],
            value=3,
            format_func=lambda value: f"{value} bar{'s' if value != 1 else ''} per tap",
        )
        controls = st.columns(4)
        controls[0].button(
            "Advance tape",
            disabled=bar >= BAR_COUNT - 1 - 6,
            use_container_width=True,
            on_click=lambda: setattr(
                st.session_state, "floor_bar", min(bar + speed, BAR_COUNT - 1 - 6)
            ),
        )
        if controls[1].button("Paper long", type="primary", use_container_width=True):
            st.session_state.floor_debrief = engine.evaluate(session, "long", bar)
            st.session_state.floor_profile = engine.profile
            st.rerun()
        if controls[2].button("Paper short", use_container_width=True):
            st.session_state.floor_debrief = engine.evaluate(session, "short", bar)
            st.session_state.floor_profile = engine.profile
            st.rerun()
        if controls[3].button("Wait / no trade", use_container_width=True):
            st.session_state.floor_debrief = engine.evaluate(session, "wait", bar)
            st.session_state.floor_profile = engine.profile
            st.rerun()
        if bar >= BAR_COUNT - 1 - 6:
            st.info(
                "The simulated day is near its close. Make your final decision or stand aside."
            )
    else:
        st.subheader("Round debrief — process before profit")
        a, b, c, d = st.columns(4)
        a.metric("Paper decision", result.action.title())
        b.metric("Timing diagnosis", result.classification.title())
        c.metric(
            "Six-bar replay",
            f"{result.pnl_points:+.3f} pts" if result.action != "wait" else "No position",
        )
        d.metric("Decision points", f"{result.decision_points:+d}")
        if result.entry_bar is not None:
            st.caption(
                f"Entry: bar {result.entry_bar + 1} at {result.reference_price:.3f} · "
                f"replay close: bar {result.exit_bar + 1} at {result.future_price:.3f}"
            )
        st.caption(
            f"Session context: {result.setup_direction} impulse · hidden reversal window was "
            f"bars {result.trap_start + 1}–{result.trap_end + 1}."
        )
        st.write(result.lesson)
        if result.in_fakeout and result.action != "wait":
            st.warning(
                "You entered during the hidden deceptive impulse. The next round will bring "
                "this kind of pressure closer to your habitual decision time."
            )
        st.markdown(f"**Next round's training focus:** {profile.focus()}.")
        st.caption(
            "The next session is retargeted using your recent entry timing and the side you "
            "choose most often. It is a behavioural drill, not an AI market predictor."
        )
        if st.button("Next adaptive round", type="primary", use_container_width=True):
            st.session_state.floor_seed += 1
            st.session_state.floor_session = engine.generate_session(st.session_state.floor_seed)
            st.session_state.floor_bar = 12
            st.session_state.floor_debrief = None
            st.rerun()

if profile.history:
    with st.expander("Recent round history"):
        st.dataframe(profile.history[-10:], use_container_width=True, hide_index=True)

with st.expander("How the learning system works"):
    st.write(
        "This is an adaptive rules-based trainer, not a neural network. It records entry timing, "
        "long/short preference, fakeout entries, chasing, countertrend attempts, and deliberate "
        "no-trade decisions. It then moves the next synthetic deceptive impulse toward your usual "
        "entry window and makes its initial direction match your most-used side. Recent mistakes "
        "weigh more heavily than old ones. The profile can be exported and restored as JSON."
    )
