from typing import TypedDict, Optional
from pydantic import BaseModel, Field

class GraphState(TypedDict):
    customer_id: str
    proposed_action: str
    confidence_score: float
    reasoning: str
    human_decision: Optional[str]
    edited_action: Optional[str]
    reviewer_id: Optional[str]
    status: Optional[str]
    churn_probability: Optional[float]
    total_operating_income: Optional[float]

class AuditEntry(BaseModel):
    timestamp: str
    agent_id: str
    action: str
    confidence: float = Field(ge=0, le=1)
    reviewer_id: str
    decision: str
