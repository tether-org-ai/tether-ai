import pytest

from tether.services.auth.throttle import (
    FREE_FAILURES,
    GLOBAL_LIMIT,
    IN_FLIGHT_WAIT_S,
    MAX_ADDRESSES,
    MAX_WAIT_S,
    LoginThrottle,
    group_of,
)


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def make() -> tuple[LoginThrottle, Clock]:
    clock = Clock()
    return LoginThrottle(clock), clock


def attempt(throttle: LoginThrottle, address: str) -> float:
    """One complete wrong sign-in: admitted, then failed. Returns the wait it was told, 0 when it was admitted."""
    wait = throttle.begin(address)
    if wait == 0:
        throttle.fail(address)
    return wait


def fail(throttle: LoginThrottle, address: str, times: int = 1) -> None:
    for _ in range(times):
        assert attempt(throttle, address) == 0


def test_the_first_five_failures_cost_nothing() -> None:
    throttle, _ = make()
    for _ in range(FREE_FAILURES - 1):
        assert throttle.begin("1.2.3.4") == 0
        assert throttle.fail("1.2.3.4").wait_s == 0
        assert throttle.wait_for("1.2.3.4") == 0


def test_the_fifth_failure_starts_a_30_second_wait_and_the_sixth_attempt_is_refused() -> None:
    throttle, clock = make()
    fail(throttle, "1.2.3.4", 4)
    assert throttle.begin("1.2.3.4") == 0
    result = throttle.fail("1.2.3.4")
    assert (result.failures, result.wait_s) == (5, 30)
    assert throttle.begin("1.2.3.4") == 30
    clock.now += 10
    assert throttle.begin("1.2.3.4") == 20
    clock.now += 20
    assert throttle.begin("1.2.3.4") == 0


def test_each_further_failure_doubles_the_wait_up_to_fifteen_minutes() -> None:
    throttle, clock = make()
    waits = []
    for _ in range(12):
        assert throttle.begin("1.2.3.4") == 0
        waits.append(throttle.fail("1.2.3.4").wait_s)
        clock.now += throttle.wait_for("1.2.3.4")
    assert waits[:4] == [0, 0, 0, 0]
    assert waits[4:9] == [30, 60, 120, 240, 480]
    assert waits[9:] == [MAX_WAIT_S] * 3


def test_other_addresses_are_not_affected_by_one_that_waits() -> None:
    throttle, _ = make()
    fail(throttle, "1.2.3.4", 5)
    assert throttle.wait_for("1.2.3.4") > 0
    assert throttle.begin("5.6.7.8") == 0


def test_a_correct_sign_in_clears_the_count_of_that_address() -> None:
    throttle, _ = make()
    fail(throttle, "1.2.3.4", 4)
    assert throttle.begin("1.2.3.4") == 0
    throttle.succeed("1.2.3.4")
    fail(throttle, "1.2.3.4", 4)
    assert throttle.wait_for("1.2.3.4") == 0, "4 + 4 failures, but the success in between started a new count"
    fail(throttle, "1.2.3.4")
    assert throttle.wait_for("1.2.3.4") == 30


def test_an_attempt_that_ended_in_an_error_of_ours_counts_for_nothing() -> None:
    throttle, _ = make()
    for _ in range(20):
        assert throttle.begin("1.2.3.4") == 0
        throttle.abandon("1.2.3.4")
    assert throttle.wait_for("1.2.3.4") == 0


def test_parallel_attempts_cannot_all_pass_before_a_failure_is_counted() -> None:
    throttle, _ = make()
    admitted = [throttle.begin("1.2.3.4") == 0 for _ in range(30)]
    assert sum(admitted) == FREE_FAILURES, "30 simultaneous attempts, only the free ones get in"
    assert throttle.begin("1.2.3.4") == IN_FLIGHT_WAIT_S


def test_in_back_off_only_one_attempt_is_in_flight_at_a_time() -> None:
    throttle, clock = make()
    fail(throttle, "1.2.3.4", 5)
    clock.now += 30
    assert throttle.begin("1.2.3.4") == 0
    assert throttle.begin("1.2.3.4") == IN_FLIGHT_WAIT_S
    throttle.fail("1.2.3.4")
    assert throttle.begin("1.2.3.4") == 60, "and its failure doubled the wait"


def test_a_refused_attempt_reserves_nothing_and_does_not_lengthen_the_wait() -> None:
    throttle, clock = make()
    fail(throttle, "1.2.3.4", 5)
    for _ in range(20):
        assert throttle.begin("1.2.3.4") > 0
    clock.now += 30
    assert throttle.begin("1.2.3.4") == 0


def test_in_flight_attempts_count_towards_the_global_limit() -> None:
    throttle, _ = make()
    admitted = sum(throttle.begin(f"10.0.{i // 250}.{i % 250}") == 0 for i in range(GLOBAL_LIMIT + 30))
    assert admitted == GLOBAL_LIMIT


def test_fifty_failures_from_many_addresses_block_every_remote_address_for_fifteen_minutes() -> None:
    throttle, clock = make()
    for i in range(GLOBAL_LIMIT - 1):
        fail(throttle, f"10.0.{i // 250}.{i % 250}")
    assert throttle.wait_for("192.0.2.1") == 0
    assert throttle.begin("10.9.9.9") == 0
    assert throttle.fail("10.9.9.9").global_block is True
    assert throttle.begin("192.0.2.1") == MAX_WAIT_S, "an address that never failed is blocked too"
    clock.now += MAX_WAIT_S
    assert throttle.begin("192.0.2.1") == 0
    throttle.abandon("192.0.2.1")
    fail(throttle, "10.8.8.8", 3)
    assert throttle.wait_for("192.0.2.1") == 0, "the next block needs 50 fresh failures"


def test_loopback_is_never_locked_out_by_the_global_block_and_does_not_cause_one() -> None:
    throttle, _ = make()
    for i in range(GLOBAL_LIMIT):
        fail(throttle, f"10.0.{i // 250}.{i % 250}")
    assert throttle.wait_for("192.0.2.1") == MAX_WAIT_S
    assert throttle.wait_for("127.0.0.1") == 0
    assert throttle.wait_for("::1") == 0
    fresh, _ = make()
    for _ in range(40):
        fresh.begin("127.0.0.1")
        fresh.fail("127.0.0.1")
    assert fresh.wait_for("192.0.2.1") == 0, "a local person's failures never block strangers or count globally"
    assert fresh.wait_for("127.0.0.1") > 0, "but the loopback address still backs off like any other"


def test_failures_older_than_an_hour_do_not_count_towards_the_global_limit() -> None:
    throttle, clock = make()
    for i in range(GLOBAL_LIMIT - 1):
        fail(throttle, f"10.0.0.{i}")
    clock.now += 3601
    assert throttle.begin("10.9.9.9") == 0
    assert throttle.fail("10.9.9.9").global_block is False


@pytest.mark.parametrize(
    ("address", "key", "loopback"),
    [
        ("203.0.113.7", "203.0.113.7", False),
        ("127.0.0.1", "127.0.0.1", True),
        ("::1", "::1/128", True),
        ("2001:db8:1:2:aaaa:bbbb:cccc:dddd", "2001:db8:1:2::/64", False),
        ("2001:db8:1:2::1", "2001:db8:1:2::/64", False),
        ("::ffff:203.0.113.7", "203.0.113.7", False),
        ("testclient", "testclient", False),
        ("unknown", "unknown", False),
    ],
)
def test_addresses_are_grouped_so_the_limits_cannot_be_dodged_cheaply(address: str, key: str, loopback: bool) -> None:
    got_key, got_loopback = group_of(address)
    assert got_loopback is loopback
    if address == "::1":
        assert got_key.startswith("::")
    else:
        assert got_key == key


def test_an_ipv6_network_shares_one_count_whatever_the_host_part() -> None:
    throttle, _ = make()
    for i in range(FREE_FAILURES):
        fail(throttle, f"2001:db8:1:2::{i + 1}")
    assert throttle.begin("2001:db8:1:2:ffff::9") > 0, "same /64, same count"
    assert throttle.begin("2001:db8:1:3::1") == 0, "another /64"


def loopback(i: int) -> str:
    """Many distinct addresses that the global block does not touch."""
    return f"127.{i // 65536}.{i // 256 % 256}.{i % 256}"


def test_a_success_while_another_attempt_is_in_flight_resets_only_the_count() -> None:
    throttle, _ = make()
    fail(throttle, "1.2.3.4", 3)
    assert throttle.begin("1.2.3.4") == 0
    assert throttle.begin("1.2.3.4") == 0
    throttle.succeed("1.2.3.4")
    throttle.abandon("1.2.3.4")
    fail(throttle, "1.2.3.4", 4)
    assert throttle.wait_for("1.2.3.4") == 0, "the count restarted at the success"


def test_the_table_of_addresses_is_bounded() -> None:
    throttle, clock = make()
    for i in range(MAX_ADDRESSES + 500):
        clock.now += 0.001
        assert throttle.begin(loopback(i)) == 0
        throttle.fail(loopback(i))
    assert len(throttle._addresses) <= MAX_ADDRESSES


def test_quiet_addresses_are_forgotten_when_the_table_is_full() -> None:
    throttle, clock = make()
    for i in range(MAX_ADDRESSES):
        assert throttle.begin(loopback(i)) == 0
        throttle.fail(loopback(i))
    clock.now += 3601
    assert throttle.begin("127.200.0.1") == 0
    assert set(throttle._addresses) == {"127.200.0.1"}
