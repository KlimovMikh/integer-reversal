from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from reversal import Reversal


@given(value=st.integers(min_value=-(2**4096), max_value=2**4096))
@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_properties(solution: Reversal, value: int) -> None:
    result = solution(value)
    assert type(result) is int
    assert result == int(str(abs(value))[::-1]) * (-1 if value < 0 else 1)
    assert solution(-value) == -result
    normalized = value
    while normalized and normalized % 10 == 0:
        normalized //= 10
    assert solution(result) == normalized
    assert solution(value * 1000) == result
