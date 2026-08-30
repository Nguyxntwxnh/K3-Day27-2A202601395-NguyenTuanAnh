from typing import Protocol, Dict, Any

class ReasoningProvider(Protocol):
    def evaluate(self, customer_id: str, churn_probability: float, total_operating_income: float) -> Dict[str, Any]:
        ...
