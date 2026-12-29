import pytest

from countersign.domain.errors import RuleError
from countersign.domain.rules import compile_condition

FACTS = {
    "amount": 6000.0,
    "channel": "mobile",
    "hour": 3,
    "payment_mode": 6,
    "gateway_bank": 58,
    "browser": 1833,
    "payer_count_1h": 2,
}


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        ("amount > 5000", True),
        ("amount > 6000", False),
        ("amount > 5000 and hour < 5", True),
        ("amount > 9000 or hour < 5", True),
        ("not amount > 5000", False),
        ("0 <= hour < 5", True),
        ("4 <= hour < 9", False),
        ("payment_mode in [3, 6, 7]", True),
        ("payment_mode not in (3, 6, 7)", False),
        ('channel == "mobile" and (hour < 2 or hour >= 3)', True),
        ("5000 < amount", True),
        ("amount > -1", True),
    ],
)
def test_evaluates(condition: str, expected: bool) -> None:
    assert compile_condition(condition).matches(FACTS) is expected


@pytest.mark.parametrize(
    "attack",
    [
        # The first of these ran a shell command on the prototype's server.
        "[k for k in ().__class__.__base__.__subclasses__() if k.__name__=='_wrap_close'][0]"
        ".__init__.__globals__['system']('id') == 0",
        "__import__('os').system('id')",
        "amount.__class__ == 1",
        "(lambda: 1)() == amount",
        "amount if amount else hour",
        "f'{amount}' == 'x'",
        "9**9**9 > amount",
        "'a' * 10 == channel",
        "(x := 5) < amount",
        "FACTS['amount'] > 1",
        "amount > 1; hour",
    ],
)
def test_rejects_anything_but_comparisons(attack: str) -> None:
    with pytest.raises(RuleError):
        compile_condition(attack)


@pytest.mark.parametrize(
    ("condition", "message"),
    [
        ("", "Write a condition"),
        ("amount >", "not a complete condition"),
        ("ammount > 5", 'no field called "ammount"'),
        ("amount", 'Compare "amount" with something'),
        ('amount > "5000"', "compares a number with a text"),
        ("channel == mobile", 'no field called "mobile"'),
        ("channel in [web]", "put it in quotes"),
        ('channel > "web"', "not with < or >"),
        ("payment_mode in []", "never match"),
        ("1 < 2", "does not use any payment field"),
        ("abs(amount) > 5", "Functions cannot be used"),
        ("amount == True", "True and False"),
        ("amount > 1 and " * 45 + "hour < 5", "characters"),
        ("(" * 300 + "amount" + ")" * 100, ""),
    ],
)
def test_errors_explain_themselves(condition: str, message: str) -> None:
    with pytest.raises(RuleError) as caught:
        compile_condition(condition)
    assert message in caught.value.detail


def test_error_points_at_the_problem() -> None:
    with pytest.raises(RuleError) as caught:
        compile_condition("amount > 5 and houre < 3")
    assert caught.value.column == 16


def test_reports_fields_used() -> None:
    assert compile_condition("amount > 5 and hour < 3").fields == {"amount", "hour"}
