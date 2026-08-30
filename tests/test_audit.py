import os
import json
import pytest
from src.audit import AuditStore
from src.models import AuditEntry

def test_audit_append(tmp_path):
    audit_file = tmp_path / "audit_log.json"
    store = AuditStore(filepath=str(audit_file))
    
    entry1 = AuditEntry(
        timestamp="2026-08-29T00:00:00Z",
        agent_id="agent_1",
        action="send_email",
        confidence=0.9,
        reviewer_id="auto",
        decision="auto_execute"
    )
    
    entry2 = AuditEntry(
        timestamp="2026-08-29T01:00:00Z",
        agent_id="agent_1",
        action="increase_credit_limit",
        confidence=0.99,
        reviewer_id="reviewer_1",
        decision="approve"
    )
    
    store.append(entry1)
    store.append(entry2)
    
    with open(str(audit_file), "r") as f:
        data = json.load(f)
        
    assert len(data) == 2
    assert data[0]["action"] == "send_email"
    assert data[1]["action"] == "increase_credit_limit"
    assert data[1]["decision"] == "approve"
