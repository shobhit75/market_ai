from floor.engine import BAR_COUNT, IntradayEngine, LearningProfile


def test_seeded_session_is_reproducible_and_uses_synthetic_prices():
    first = IntradayEngine().generate_session(123)
    second = IntradayEngine().generate_session(123)
    assert first == second
    assert len(first.closes) == BAR_COUNT
    assert first.closes[0] == 100.0
    assert first.setup_direction in {"up", "down"}
    assert 20 <= first.trap_start < first.trap_end < 60


def test_fakeout_entry_is_classified_and_teaches_confirmation():
    profile = LearningProfile()
    engine = IntradayEngine(profile)
    session = engine.generate_session(81)
    action = "long" if session.setup_direction == "up" else "short"
    result = engine.evaluate(session, action, session.trap_start)
    assert result.in_fakeout is True
    assert result.classification == "fakeout-zone entry"
    assert "completed-bar close" in result.lesson
    assert profile.rounds == 1
    assert profile.early_fakeout_entries == 1
    assert profile.history[-1]["decision_points"] == -2


def test_waiting_inside_deceptive_window_is_rewarded():
    profile = LearningProfile()
    engine = IntradayEngine(profile)
    session = engine.generate_session(24)
    result = engine.evaluate(session, "wait", session.trap_start)
    assert result.classification == "protected capital"
    assert result.pnl_points == 0
    assert result.decision_points == 2
    assert profile.protected_waits == 1
    assert profile.simulated_losses == 0


def test_wait_outside_deceptive_window_is_valid_but_neutral():
    profile = LearningProfile()
    engine = IntradayEngine(profile)
    session = engine.generate_session(24)
    result = engine.evaluate(session, "wait", 12)
    assert result.classification == "stood aside"
    assert result.decision_points == 1
    assert profile.waits == 1


def test_next_round_retargets_repeated_early_fakeout_timing():
    baseline = IntradayEngine().generate_session(27)
    profile = LearningProfile(early_fakeout_entries=8, rounds=8)
    learned = IntradayEngine(profile).generate_session(27)
    assert learned.focus_at_start == "early fakeout entries"
    assert learned.trap_start < baseline.trap_start


def test_next_round_moves_fakeout_later_for_repeated_chasing():
    baseline = IntradayEngine().generate_session(27)
    profile = LearningProfile(chase_entries=8, rounds=8)
    learned = IntradayEngine(profile).generate_session(27)
    assert learned.focus_at_start == "chasing an extended move"
    assert learned.trap_start > baseline.trap_start


def test_next_round_targets_habitual_entry_time_and_preferred_side():
    profile = LearningProfile(
        entry_bars=[22, 23, 24, 23, 22],
        action_counts={"long": 5, "short": 1},
    )
    session = IntradayEngine(profile).generate_session(27)
    assert abs(session.trap_start - 23) <= 6
    assert session.setup_direction == "up"


def test_learning_profile_round_trips_and_limits_history():
    original = LearningProfile(
        rounds=4,
        entry_bars=list(range(40)),
        history=[{"classification": "fakeout-zone entry"} for _ in range(40)],
        action_counts={"long": 3, "short": 1},
    )
    restored = LearningProfile.from_dict(original.to_dict())
    assert restored.rounds == 4
    assert len(restored.entry_bars) == 30
    assert len(restored.history) == 30
    assert restored.preferred_action() == "long"
    assert restored.level == 2


def test_replay_requires_room_for_full_horizon():
    engine = IntradayEngine()
    session = engine.generate_session(7)
    try:
        engine.evaluate(session, "long", BAR_COUNT - 6)
    except ValueError as exc:
        assert "insufficient replay bars" in str(exc)
    else:
        raise AssertionError("Expected invalid late decision to be rejected")
