# Lab 27: Xây dựng hệ thống Agent Human-in-the-Loop (HITL)

**Học viên:** Nguyễn Tuấn Anh  
**Mã học viên:** 2A202601395  
**Chủ đề:** LangGraph Workflow đánh giá rủi ro khách hàng rời bỏ (Churn Risk) kết hợp Human-in-the-Loop & Audit Logging.

---

## 📌 Tổng quan kiến trúc

Hệ thống đánh giá rủi ro rời bỏ của khách hàng và đưa ra đề xuất hành động (`send_email` hoặc `increase_credit_limit`). Toàn bộ luồng được kiểm soát chặt chẽ bằng cơ chế **Human-in-the-Loop (HITL)** với LangGraph:

```mermaid
flowchart TD
    A[Customer Data] --> B[evaluate_customer]
    B --> C{route_action}
    C -->|Low-risk & Confidence >= 0.85| D[execute_low_risk_action]
    C -->|High-risk hoặc Confidence < 0.85| E[Interrupt trước execute_high_risk_action]
    E --> F[Streamlit Human Review]
    F -->|Approve / Reject / Edit| G[Update State]
    G --> H[Resume Graph]
    H --> I[execute_high_risk_action]
    D --> J[Ghi Audit Log]
    I --> J
```

### Quy tắc Hard Policy & Confidence Routing
1. **Hard Policy Rule**: Hành động tài chính nhạy cảm (`increase_credit_limit`) **luôn luôn** phải dừng lại để con người duyệt, bất kể confidence score của model là bao nhiêu.
2. **Confidence Threshold**: Hành động `send_email` chỉ được auto-execute khi confidence $\ge 0.85$. Nếu confidence $< 0.85$, workflow sẽ chuyển sang nhánh chờ duyệt của con người.
3. **Audit Trail**: Mọi hành vi (tự động hoặc qua can thiệp con người: approve/reject/edit) đều được ghi lại vào `audit_log.json` theo chuẩn Pydantic schema `AuditEntry`.

---

## 📁 Cấu trúc thư mục

```text
.
├── app.py               # Streamlit UI & Human Approval Interface
├── graph.py             # LangGraph state, nodes, routing, compile graph
├── models.py            # Pydantic schemas (AuditEntry) & GraphState export
├── run_workflow.py      # CLI demo chạy workflow trực tiếp
├── requirement.md       # Cẩm nang chi tiết về LangGraph HITL
├── requirements.txt     # Danh sách thư viện phụ thuộc
├── audit_log.json       # File lưu trữ lịch sử audit trail
├── src/
│   ├── audit.py         # Module quản lý ghi log audit
│   ├── models.py        # Định nghĩa GraphState và AuditEntry
│   ├── policies.py      # Routing logic và Hard policy rules
│   ├── workflow.py      # Graph construction và node handlers
│   └── providers/       # Agent reasoning providers (mock/llm)
│       ├── base.py
│       └── mock.py
└── tests/               # Bộ unit tests
    ├── test_audit.py
    ├── test_interrupt.py
    └── test_routing.py
```

---

## 🚀 Cài đặt & Hướng dẫn sử dụng

### 1. Cài đặt môi trường
```bash
pip install -r requirements.txt
```

### 2. Chạy thử nghiệm qua CLI
```bash
python run_workflow.py
```

### 3. Khởi chạy giao diện Streamlit
```bash
streamlit run app.py
```

### 4. Chạy kiểm thử tự động (Unit Tests)
```bash
pytest -v
```
