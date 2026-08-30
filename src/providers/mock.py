from .base import ReasoningProvider
from typing import Dict, Any

class MockReasoningProvider(ReasoningProvider):
    def evaluate(self, customer_id: str, churn_probability: float, total_operating_income: float) -> Dict[str, Any]:
        # Deterministic logic for lab
        if churn_probability > 0.7 or total_operating_income > 100000:
            return {
                "proposed_action": "increase_credit_limit",
                "confidence_score": 0.99 if churn_probability > 0.9 else 0.75,
                "reasoning": "High churn risk or high income detected. Needs manual review for credit limit increase."
            }
        else:
            return {
                "proposed_action": "send_email",
                "confidence_score": 0.90 if churn_probability < 0.3 else 0.80,
                "reasoning": "Low risk. Sending retention email."
            }
