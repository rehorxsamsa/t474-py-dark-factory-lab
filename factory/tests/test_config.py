from decimal import Decimal

import pytest
from django.core.exceptions import ImproperlyConfigured

from config.env import env_bool, env_decimal, env_int, env_str, require_env
from core.tickets import TicketStatus


def test_require_env_returns_value() -> None:
    assert require_env("X", {"X": " value "}) == "value"


@pytest.mark.parametrize("environ", [{}, {"X": ""}, {"X": "   "}])
def test_require_env_fails_on_missing_or_blank(environ: dict[str, str]) -> None:
    with pytest.raises(ImproperlyConfigured, match="X"):
        require_env("X", environ)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("1", True), ("true", True), ("Yes", True), ("0", False), ("no", False), ("", True)],
)
def test_env_bool(raw: str, expected: bool) -> None:
    assert env_bool("FLAG", default=True, environ={"FLAG": raw}) is expected


def test_terminal_states() -> None:
    terminal = {status for status in TicketStatus if status.is_terminal}

    assert terminal == {TicketStatus.MERGED, TicketStatus.REJECTED, TicketStatus.ESCALATED}


def test_env_int_and_decimal() -> None:
    assert env_int("N", 3, {}) == 3
    assert env_int("N", 3, {"N": " 7 "}) == 7
    assert env_decimal("D", Decimal("1"), {"D": "2.50"}) == Decimal("2.50")
    assert env_str("S", "x", {"S": "  "}) == "x"


@pytest.mark.parametrize(("helper", "raw"), [(env_int, "tři"), (env_decimal, "pět dolarů")])
def test_env_numbers_reject_garbage(helper: object, raw: str) -> None:
    assert callable(helper)
    with pytest.raises(ImproperlyConfigured, match="X"):
        helper("X", 0, {"X": raw})
