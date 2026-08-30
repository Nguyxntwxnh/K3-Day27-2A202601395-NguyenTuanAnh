import json
import os
from datetime import datetime
from .models import AuditEntry

AUDIT_FILE = "audit_log.json"

class AuditStore:
    def __init__(self, filepath: str = AUDIT_FILE):
        self.filepath = filepath
        if not os.path.exists(self.filepath):
            with open(self.filepath, 'w') as f:
                json.dump([], f)
                
    def append(self, entry: AuditEntry):
        with open(self.filepath, 'r') as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError:
                data = []
                
        data.append(entry.model_dump())
        
        with open(self.filepath, 'w') as f:
            json.dump(data, f, indent=2)

audit_store = AuditStore()
