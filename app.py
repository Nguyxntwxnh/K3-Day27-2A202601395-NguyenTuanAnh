import streamlit as st
import uuid
import json
import os
from graph import build_workflow

st.set_page_config(page_title="Churn Risk Agent", layout="wide")

if "workflow_graph" not in st.session_state:
    st.session_state.workflow_graph = build_workflow()

graph = st.session_state.workflow_graph

st.title("Customer Churn Risk HITL Workflow")

# Initialize session state for inputs
if "customer_id" not in st.session_state:
    st.session_state.customer_id = f"CUST-{uuid.uuid4().hex[:6].upper()}"
if "thread_id" not in st.session_state:
    st.session_state.thread_id = str(uuid.uuid4())

with st.sidebar:
    st.header("New Customer")
    with st.form("customer_form"):
        cust_id = st.text_input("Customer ID", value=st.session_state.customer_id)
        churn_prob = st.slider("Churn Probability", 0.0, 1.0, 0.5)
        income = st.number_input("Total Operating Income", min_value=0, value=50000, step=5000)
        submitted = st.form_submit_button("Evaluate")
        
        if submitted:
            st.session_state.customer_id = cust_id
            st.session_state.thread_id = str(uuid.uuid4())
            
            config = {"configurable": {"thread_id": st.session_state.thread_id}}
            initial_state = {
                "customer_id": cust_id,
                "churn_probability": churn_prob,
                "total_operating_income": income
            }
            graph.invoke(initial_state, config)
            st.rerun()

config = {"configurable": {"thread_id": st.session_state.thread_id}}
snapshot = graph.get_state(config)

if snapshot.values:
    state = snapshot.values
    st.header("Workflow Status")
    
    with st.container(border=True):
        col1, col2, col3 = st.columns(3)
        col1.metric("Customer ID", state.get("customer_id"))
        col2.metric("Proposed Action", state.get("proposed_action"))
        col3.metric("Confidence Score", f"{state.get('confidence_score', 0):.2f}")
        
        st.write("**Reasoning:**")
        st.info(state.get("reasoning", "No reasoning provided"))
        
        st.write(f"**Status:** `{state.get('status', 'unknown')}`")
        
        if len(snapshot.next) > 0 and snapshot.next[0] == "execute_high_risk_action":
            st.warning("⚠️ Pending Human Review: High Risk Action or Low Confidence")
            
            reviewer_id = st.text_input("Reviewer ID", value="admin")
            edited_action = st.text_input("Edited Action (if editing)", value=state.get("proposed_action"))
            
            with st.container(border=False):
                c1, c2, c3 = st.columns(3)
                
                with c1:
                    if st.button("Approve", use_container_width=True, type="primary"):
                        graph.update_state(
                            config,
                            {"human_decision": "approve", "reviewer_id": reviewer_id}
                        )
                        graph.invoke(None, config)
                        st.rerun()
                with c2:
                    if st.button("Reject", use_container_width=True):
                        graph.update_state(
                            config,
                            {"human_decision": "reject", "reviewer_id": reviewer_id}
                        )
                        graph.invoke(None, config)
                        st.rerun()
                with c3:
                    if st.button("Edit & Execute", use_container_width=True):
                        graph.update_state(
                            config,
                            {"human_decision": "edit", "reviewer_id": reviewer_id, "edited_action": edited_action}
                        )
                        graph.invoke(None, config)
                        st.rerun()

st.header("Audit Log")
if os.path.exists("audit_log.json"):
    with open("audit_log.json", "r") as f:
        try:
            logs = json.load(f)
            st.dataframe(logs, use_container_width=True)
        except json.JSONDecodeError:
            st.write("Audit log is empty.")
else:
    st.write("No audit logs yet.")
