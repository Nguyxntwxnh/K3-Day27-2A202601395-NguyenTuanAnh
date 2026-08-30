from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from datetime import datetime, timezone
import json

from .models import GraphState, AuditEntry
from .policies import route_action
from .providers.mock import MockReasoningProvider
from .audit import audit_store

provider = MockReasoningProvider()

def evaluate_customer(state: GraphState) -> dict:
    customer_id = state.get("customer_id", "unknown")
    churn_prob = state.get("churn_probability", 0.0)
    income = state.get("total_operating_income", 0.0)
    
    result = provider.evaluate(customer_id, churn_prob, income)
    return {
        "proposed_action": result["proposed_action"],
        "confidence_score": result["confidence_score"],
        "reasoning": result["reasoning"],
        "status": "evaluated"
    }

def execute_low_risk_action(state: GraphState) -> dict:
    # Log to audit
    audit_store.append(AuditEntry(
        timestamp=datetime.now(timezone.utc).isoformat(),
        agent_id="system",
        action=state["proposed_action"],
        confidence=state["confidence_score"],
        reviewer_id="auto",
        decision="auto_execute"
    ))
    return {"status": "auto_executed"}

def execute_high_risk_action(state: GraphState) -> dict:
    decision = state.get("human_decision")
    reviewer = state.get("reviewer_id", "unknown")
    
    if not decision:
        raise ValueError("Human decision is required")
        
    action_to_log = state["proposed_action"]
    status = ""
    
    if decision == "approve":
        status = "human_approved_executed"
    elif decision == "reject":
        status = "rejected"
    elif decision == "edit":
        edited_action = state.get("edited_action")
        if not edited_action:
            raise ValueError("edited_action required when decision is edit")
        action_to_log = edited_action
        status = "human_edited_executed"
    else:
        raise ValueError(f"Invalid decision: {decision}")

    audit_store.append(AuditEntry(
        timestamp=datetime.now(timezone.utc).isoformat(),
        agent_id="system",
        action=action_to_log,
        confidence=state["confidence_score"],
        reviewer_id=reviewer,
        decision=decision
    ))

    update_dict = {"status": status}
    if decision == "edit":
        update_dict["proposed_action"] = action_to_log
        
    return update_dict

def build_workflow():
    builder = StateGraph(GraphState)
    builder.add_node("evaluate_customer", evaluate_customer)
    builder.add_node("execute_low_risk_action", execute_low_risk_action)
    builder.add_node("execute_high_risk_action", execute_high_risk_action)
    
    builder.add_edge(START, "evaluate_customer")
    builder.add_conditional_edges("evaluate_customer", route_action)
    builder.add_edge("execute_low_risk_action", END)
    builder.add_edge("execute_high_risk_action", END)
    
    memory = MemorySaver()
    graph = builder.compile(
        checkpointer=memory,
        interrupt_before=["execute_high_risk_action"]
    )
    return graph
