import uuid
import sys
from graph import build_workflow
from pprint import pprint

def main():
    graph = build_workflow()
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    
    print("--- HITL Workflow CLI Demo ---")
    
    # 1. High risk example
    print("\n[Scenario 1] High churn probability (requires manual review)")
    initial_state = {
        "customer_id": "CUST-CLI-1",
        "churn_probability": 0.95,
        "total_operating_income": 50000
    }
    
    print("Invoking graph...")
    graph.invoke(initial_state, config)
    snapshot = graph.get_state(config)
    
    print("\nPending Checkpoint:")
    state = snapshot.values
    print(f"Action: {state['proposed_action']} (Confidence: {state['confidence_score']})")
    print(f"Next node to execute: {snapshot.next}")
    
    print("\nSimulating Human Review -> Edit...")
    graph.update_state(config, {
        "human_decision": "edit",
        "reviewer_id": "cli_admin",
        "edited_action": "send_email_and_discount"
    })
    
    print("Resuming graph...")
    graph.invoke(None, config)
    
    snapshot = graph.get_state(config)
    print("\nCompleted State:")
    pprint(snapshot.values)
    
    
    # 2. Low risk example
    print("\n[Scenario 2] Low risk (auto-executes)")
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    
    initial_state = {
        "customer_id": "CUST-CLI-2",
        "churn_probability": 0.1,
        "total_operating_income": 30000
    }
    
    print("Invoking graph...")
    graph.invoke(initial_state, config)
    
    snapshot = graph.get_state(config)
    print("\nCompleted State:")
    pprint(snapshot.values)

if __name__ == "__main__":
    main()
