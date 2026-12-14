from floor.engine import BAR_COUNT, IntradayEngine, LearningProfile


def test_seeded_session_is_reproducible_and_never_uses_live_market_data():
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
    result = engine.evaluate(
        session, session.setup_direction == "up" and "long" or "short", session.trap_start
    )
    assert result.in_fakeout is True
    assert result.classification == "fakeout-zone entry"
    assert "completed-bar close" in result.lesson
    assert profile.rounds == 1
    assert profile.early_fakeout_entries == 1
    assert len(profile.history) == 1


def test_wait_counts_as_a_deliberate_decision_without_simulated_loss():
    profile = LearningProfile()
    engine = IntradayEngine(profile)
    session = engine.generate_session(24)
    result = engine.evaluate(session, "wait", 18)
    assert result.classification == "stood aside"
    assert result.pnl_points == 0
    assert profile.waits == 1
    assert profile.simulated_losses == 0


def test_next_round_retargets_repeated_timing_mistake():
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


def test_replay_requires_room_for_full_horizon():
    engine = IntradayEngine()
    session = engine.generate_session(7)
    try:
        engine.evaluate(session, "long", BAR_COUNT - 6)
    except ValueError as exc:
        assert "insufficient replay bars" in str(exc)
    else:
        raise AssertionError("Expected invalid late decision to be rejected")
