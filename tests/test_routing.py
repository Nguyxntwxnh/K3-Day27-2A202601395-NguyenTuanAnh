import pytest
from src.policies import route_action

def test_hard_rule_wins_over_confidence():
    state = {
        "proposed_action": "increase_credit_limit",
        "confidence_score": 0.99,
    }
    assert route_action(state) == "execute_high_risk_action"

@pytest.mark.parametrize("confidence, expected", [
    (0.84, "execute_high_risk_action"),
    (0.85, "execute_low_risk_action"),
    (0.86, "execute_low_risk_action"),
    (0.99, "execute_low_risk_action"),
])
def test_send_email_routing(confidence, expected):
    state = {
        "proposed_action": "send_email",
        "confidence_score": confidence,
    }
    assert route_action(state) == expected
