"""Accelerated synthetic intraday drill; sales lead scraper remains the home screen."""

from __future__ import annotations

import random
import sys
from pathlib import Path

import altair as alt
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from floor.engine import BAR_COUNT, IntradayEngine, LearningProfile  # noqa: E402

st.set_page_config(page_title="Accelerated Intraday Lab", page_icon="📉", layout="wide")
st.title("Accelerated intraday lab")
st.caption(
    "Synthetic five-minute sessions. Fast-forward through the tape, decide whether to paper trade, "
    "and learn from timing—not just the outcome."
)
st.warning(
    "Practice only: no live prices, brokerage, order routing, or financial advice. Sessions are "
    "generated; results are not a forecast."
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
    st.subheader("Your practice profile")
    st.metric("Rounds reviewed", profile.rounds)
    st.metric("Wait / no-trade decisions", profile.waits)
    st.metric("Fakeout-zone entries", profile.early_fakeout_entries)
    st.metric("Chased moves", profile.chase_entries)
    st.metric("Current drill focus", profile.focus())
    st.caption(
        "The engine uses these patterns to adjust where the next synthetic fakeout appears. "
        "The profile is session-only."
    )
    if st.button("Reset practice profile", use_container_width=True):
        st.session_state.floor_profile = LearningProfile()
        st.session_state.floor_session = None
        st.session_state.floor_bar = 12
        st.session_state.floor_debrief = None
        st.rerun()

if st.session_state.floor_session is None:
    st.subheader("A short market replay, not a toy portfolio")
    st.write(
        "Each round is a synthetic 6.5-hour session of 78 five-minute bars. The deceptive move "
        "is hidden until you decide. Choose paper long, paper short, or wait; later rounds adapt "
        "to repeated timing habits."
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
            f"**Setup context:** {session.setup_name} &nbsp; · &nbsp; "
            f"**Elapsed:** {visible_end * 5} simulated minutes"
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
                tooltip=[alt.Tooltip("bar:Q", title="Bar"), alt.Tooltip("price:Q", format=".3f")],
            )
            .properties(height=320)
        )
        st.altair_chart(price_chart, use_container_width=True)
    with right:
        st.metric("Bars revealed", f"{visible_end} / {BAR_COUNT}")
        st.metric("Move since open", f"{visible[-1] - visible[0]:+.2f} pts")
        st.metric("Last 5-bar move", f"{visible[-1] - visible[max(0, len(visible) - 6)]:+.2f} pts")
        st.caption(f"Synthetic volatility: {session.volatility:.3f} point/bar")

    if st.session_state.floor_debrief is None:
        st.subheader("Choose when to act")
        st.write(
            "The next six bars are revealed after your decision. Consider confirmation, "
            "invalidation, and whether the move is already extended."
        )
        speed = st.select_slider(
            "Accelerate the session",
            options=[1, 3, 6, 12],
            value=3,
            format_func=lambda value: f"{value} bar{'s' if value != 1 else ''} per tap",
        )
        controls = st.columns(4)
        controls[0].button(
            "Advance market",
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
                "The session is near its close. Decide now or wait; there is not enough replay "
                "left for another advance."
            )
    else:
        st.subheader("Decision debrief")
        a, b, c = st.columns(3)
        a.metric("Paper decision", result.action.title())
        b.metric("Timing review", result.classification.title())
        c.metric(
            "Six-bar replay",
            f"{result.pnl_points:+.3f} pts" if result.action != "wait" else "No position",
        )
        if result.entry_bar is not None:
            st.caption(
                f"Entry: bar {result.entry_bar + 1} at {result.reference_price:.3f} · "
                f"replay close: bar {result.exit_bar + 1} at {result.future_price:.3f}"
            )
        st.caption(
            f"Session context: {result.setup_direction} setup · deceptive window was bars "
            f"{result.trap_start + 1}–{result.trap_end + 1}."
        )
        st.write(result.lesson)
        if result.in_fakeout:
            st.warning(
                "This entry fell inside the hidden deceptive push. Learn the cue; do not chase the "
                "simulated score."
            )
        st.markdown(f"**The next round will focus on:** {profile.focus()}.")
        if st.button("Next adaptive round", type="primary", use_container_width=True):
            st.session_state.floor_seed += 1
            st.session_state.floor_session = engine.generate_session(st.session_state.floor_seed)
            st.session_state.floor_bar = 12
            st.session_state.floor_debrief = None
            st.rerun()

with st.expander("What the engine adapts—and what it does not"):
    st.write(
        "The engine records early fakeout entries, chasing, unconfirmed countertrend entries, or "
        "waiting. It shifts the next synthetic trap toward the most repeated behavior and reviews "
        "the following six bars. It does not train an AI model, use historical data, recommend "
        "trades, or estimate profitability. Treat this as a controlled decision drill—not an edge "
        "in a real market."
    )
