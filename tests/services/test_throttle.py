from tether.services.auth.throttle import (
    FREE_FAILURES,
    GLOBAL_LIMIT,
    MAX_ADDRESSES,
    MAX_WAIT_S,
    LoginThrottle,
)


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def make() -> tuple[LoginThrottle, Clock]:
    clock = Clock()
    return LoginThrottle(clock), clock


def fail(throttle: LoginThrottle, address: str, times: int = 1) -> None:
    for _ in range(times):
        throttle.record_failure(address)


def test_the_first_five_failures_cost_nothing() -> None:
    throttle, _ = make()
    for _ in range(FREE_FAILURES - 1):
        assert throttle.record_failure("1.2.3.4").wait_s == 0
        assert throttle.wait_for("1.2.3.4") == 0


def test_the_fifth_failure_starts_a_30_second_wait_and_the_sixth_attempt_is_refused() -> None:
    throttle, clock = make()
    fail(throttle, "1.2.3.4", 4)
    result = throttle.record_failure("1.2.3.4")
    assert (result.failures, result.wait_s) == (5, 30)
    assert throttle.wait_for("1.2.3.4") == 30
    clock.now += 10
    assert throttle.wait_for("1.2.3.4") == 20
    clock.now += 20
    assert throttle.wait_for("1.2.3.4") == 0


def test_each_further_failure_doubles_the_wait_up_to_fifteen_minutes() -> None:
    throttle, clock = make()
    waits = []
    for _ in range(12):
        waits.append(throttle.record_failure("1.2.3.4").wait_s)
        clock.now += throttle.wait_for("1.2.3.4")
    assert waits[:4] == [0, 0, 0, 0]
    assert waits[4:9] == [30, 60, 120, 240, 480]
    assert waits[9:] == [MAX_WAIT_S] * 3


def test_other_addresses_are_not_affected_by_one_that_waits() -> None:
    throttle, _ = make()
    fail(throttle, "1.2.3.4", 8)
    assert throttle.wait_for("1.2.3.4") > 0
    assert throttle.wait_for("5.6.7.8") == 0


def test_a_correct_sign_in_clears_the_count_of_that_address() -> None:
    throttle, clock = make()
    fail(throttle, "1.2.3.4", 4)
    throttle.record_success("1.2.3.4")
    fail(throttle, "1.2.3.4", 4)
    assert throttle.wait_for("1.2.3.4") == 0, "4 + 4 failures, but the success in between started a new count"
    throttle.record_failure("1.2.3.4")
    clock.now += 0
    assert throttle.wait_for("1.2.3.4") == 30


def test_fifty_failures_from_many_addresses_block_everyone_for_fifteen_minutes() -> None:
    throttle, clock = make()
    for i in range(GLOBAL_LIMIT - 1):
        assert throttle.record_failure(f"10.0.{i // 250}.{i % 250}").global_block is False
    assert throttle.wait_for("192.0.2.1") == 0
    last = throttle.record_failure("10.9.9.9")
    assert last.global_block is True
    assert throttle.wait_for("192.0.2.1") == MAX_WAIT_S, "an address that never failed is blocked too"
    clock.now += MAX_WAIT_S
    assert throttle.wait_for("192.0.2.1") == 0
    fail(throttle, "10.8.8.8", 3)
    assert throttle.wait_for("192.0.2.1") == 0, "the next block needs 50 fresh failures"


def test_failures_older_than_an_hour_do_not_count_towards_the_global_limit() -> None:
    throttle, clock = make()
    for i in range(GLOBAL_LIMIT - 1):
        throttle.record_failure(f"10.0.0.{i}")
    clock.now += 3601
    assert throttle.record_failure("10.9.9.9").global_block is False


def test_the_table_of_addresses_is_bounded() -> None:
    throttle, clock = make()
    for i in range(MAX_ADDRESSES + 500):
        clock.now += 0.001
        throttle.record_failure(f"a{i}")
    assert len(throttle._addresses) <= MAX_ADDRESSES


def test_quiet_addresses_are_forgotten_when_the_table_is_full() -> None:
    throttle, clock = make()
    for i in range(MAX_ADDRESSES):
        throttle.record_failure(f"old{i}")
    clock.now += 3601
    throttle.record_failure("new")
    assert set(throttle._addresses) == {"new"}
