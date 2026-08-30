import pytest
import uuid
from graph import build_workflow

def test_interrupt_and_resume():
    graph = build_workflow()
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    
    # High risk -> should interrupt
    initial_state = {
        "customer_id": "CUST-TEST",
        "churn_probability": 0.99,
        "total_operating_income": 150000
    }
    
    # 1. Invoke
    graph.invoke(initial_state, config)
    snapshot = graph.get_state(config)
    
    # Check pending state
    assert len(snapshot.next) > 0
    assert snapshot.next[0] == "execute_high_risk_action"
    assert snapshot.values["status"] == "evaluated"
    assert "human_decision" not in snapshot.values or snapshot.values["human_decision"] is None
    
    # 2. Update state (Human Review - Approve)
    graph.update_state(config, {
        "human_decision": "approve",
        "reviewer_id": "tester1"
    })
    
    # 3. Resume
    graph.invoke(None, config)
    snapshot = graph.get_state(config)
    
    # Check completed state
    assert len(snapshot.next) == 0
    assert snapshot.values["status"] == "human_approved_executed"
    assert snapshot.values["reviewer_id"] == "tester1"
