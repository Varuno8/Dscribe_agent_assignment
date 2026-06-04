from safety.caps import NoProgressBreaker


def test_no_progress_breaker_trips_after_limit():
    b = NoProgressBreaker(limit=3)
    assert not b.update("a")          # changed (first)
    assert not b.update("a")          # 1 identical
    assert not b.update("a")          # 2 identical
    assert b.update("a")              # 3 identical -> trip


def test_progress_resets_counter():
    b = NoProgressBreaker(limit=2)
    b.update("a"); b.update("a")
    assert not b.update("b")          # state changed -> reset
    assert not b.update("b")
    assert b.update("b")


def test_failure_bumps_toward_limit():
    b = NoProgressBreaker(limit=2)
    assert not b.bump_failure()
    assert b.bump_failure()
