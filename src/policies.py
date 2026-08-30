from .models import GraphState

def route_action(state: GraphState) -> str:
    action = state["proposed_action"]
    confidence = state["confidence_score"]

    if action == "increase_credit_limit":
        return "execute_high_risk_action"

    if action == "send_email" and confidence >= 0.85:
        return "execute_low_risk_action"

    return "execute_high_risk_action"
