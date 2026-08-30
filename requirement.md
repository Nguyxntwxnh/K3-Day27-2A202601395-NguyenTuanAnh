# Cẩm nang xây dựng Agent Human-in-the-Loop với LangGraph

Tài liệu này dành cho người mới học cách xây dựng một workflow agent có kiểm soát
của con người. Ví dụ xuyên suốt là hệ thống đánh giá churn risk và đề xuất hành
động giữ chân khách hàng.

Mục tiêu không chỉ là chạy được code, mà còn hiểu:

- Vì sao agent cần state và checkpoint.
- Khi nào được auto-execute, khi nào phải human review.
- Vì sao hard policy phải đứng trước confidence.
- Cách graph dừng, giữ nguyên state và tiếp tục chạy.
- Cách Streamlit giao tiếp với một workflow bị interrupt.
- Cách tạo audit trail có khả năng truy vết.
- Sự khác nhau giữa kiến trúc lab và production.

---

## 1. Bài toán cần giải quyết

Một agent nhận dữ liệu khách hàng, đánh giá churn probability và đề xuất action:

- `send_email`: tác động thấp, có thể tự động thực thi trong một số trường hợp.
- `increase_credit_limit`: tác động tài chính, luôn cần con người duyệt.

Agent còn trả về:

- `confidence_score`: mức chắc chắn của agent.
- `reasoning`: lý do đưa ra đề xuất.

Điểm quan trọng: confidence cao không phải quyền thực thi. Một action nhạy cảm
vẫn phải bị hard policy chặn lại.

```mermaid
flowchart TD
    A[Customer data] --> B[evaluate_customer]
    B --> C{route_action}
    C -->|Low risk + confidence >= 0.85| D[execute_low_risk_action]
    C -->|High risk hoặc confidence < 0.85| E[Interrupt trước high-risk node]
    E --> F[Streamlit human review]
    F -->|Approve / Reject / Edit| G[Update state]
    G --> H[Resume graph]
    H --> I[execute_high_risk_action]
    D --> J[Audit log]
    I --> J
```

---

## 2. Kiến thức nền cần biết

### 2.1 Workflow khác chatbot ở điểm nào?

Chatbot thường nhận message và sinh response. Workflow có:

- Trạng thái rõ ràng.
- Các bước xử lý xác định.
- Nhánh điều kiện.
- Policy kiểm soát.
- Khả năng dừng và tiếp tục.
- Side effect như gửi email, thay đổi hạn mức hoặc ghi database.

Khi agent có thể tạo side effect, kiến trúc workflow an toàn hơn việc để LLM tự
quyết định mọi thứ trong một prompt duy nhất.

### 2.2 Human-in-the-Loop là gì?

Human-in-the-Loop (HITL) là cơ chế đưa con người vào một điểm kiểm soát của hệ
thống. Reviewer có thể:

- **Approve**: đồng ý action.
- **Reject**: hủy action.
- **Edit**: thay đổi action hoặc tham số rồi mới thực thi.

HITL phù hợp với:

- Quyết định tài chính.
- Xóa hoặc thay đổi dữ liệu quan trọng.
- Gửi nội dung ra bên ngoài.
- Quyết định pháp lý/compliance.
- Trường hợp model không chắc chắn.

### 2.3 State machine

LangGraph có thể được hiểu như một state machine:

- **State**: dữ liệu hiện tại của workflow.
- **Node**: hàm đọc state và trả về phần state cần cập nhật.
- **Edge**: đường chuyển giữa các node.
- **Conditional edge**: chọn đường đi dựa trên state.
- **Checkpoint**: snapshot của state tại một thời điểm.
- **Interrupt**: tạm dừng trước hoặc sau node.

Node nên trả về dữ liệu, không nên tự quyết định đường đi nếu routing đã được giao
cho conditional edge. Tách hai trách nhiệm giúp code dễ kiểm thử.

---

## 3. Thiết kế State và schema

### 3.1 GraphState

State tối thiểu:

```python
from typing import TypedDict


class GraphState(TypedDict):
    customer_id: str
    proposed_action: str
    confidence_score: float
    reasoning: str
    human_decision: str | None
```

Trong dự án thực tế có thể bổ sung:

- `customer_data`: input đã chuẩn hóa.
- `reviewer_id`: người thực hiện review.
- `edited_action`: action sau khi sửa.
- `status`: trạng thái nghiệp vụ.
- `audit_entries`: log thuộc workflow hiện tại.

Không nên nhét object không serialize được vào state nếu dùng persistent
checkpointer. State nên chứa dict, list, string, number hoặc model có thể serialize.

### 3.2 Pydantic và TypedDict khác nhau thế nào?

`TypedDict` mô tả shape cho type checker nhưng không tự validate runtime.
Pydantic `BaseModel` thực hiện validation thật khi chương trình chạy.

Thông thường:

- Dùng `TypedDict` cho LangGraph state.
- Dùng Pydantic cho input, output có schema và audit record.

### 3.3 AuditEntry

```python
from pydantic import BaseModel, Field


class AuditEntry(BaseModel):
    timestamp: str
    agent_id: str
    action: str
    confidence: float = Field(ge=0, le=1)
    reviewer_id: str
    decision: str
```

Audit cần trả lời được sáu câu hỏi:

1. Khi nào quyết định xảy ra?
2. Agent nào đề xuất?
3. Action nào được đề xuất/thực thi?
4. Confidence là bao nhiêu?
5. Ai review?
6. Quyết định cuối là gì?

---

## 4. Agent reasoning node

Node có contract đơn giản:

```python
def evaluate_customer(state: GraphState) -> dict:
    return {
        "proposed_action": "send_email",
        "confidence_score": 0.90,
        "reasoning": "...",
    }
```

### 4.1 Có bắt buộc dùng LLM không?

Không. Bài lab cho phép mock output hoặc rule-based agent. Dùng mock có lợi ích:

- Không cần API key.
- Không phát sinh chi phí.
- Kết quả deterministic, dễ test và demo.
- Tập trung học LangGraph/HITL thay vì prompt engineering.

### 4.2 Nếu dùng LLM thật

Nên đặt LLM sau một interface:

```text
evaluate_customer
      |
      +-- MockReasoningProvider       # local/test
      |
      +-- LLMReasoningProvider        # production/optional
```

Output LLM phải được parse vào Pydantic model. Không dùng text tự do làm input
trực tiếp cho action executor. API key phải nằm trong secret store hoặc `.env`
cục bộ và không được commit.

### 4.3 Confidence không phải churn probability

- `churn_probability`: xác suất khách hàng rời bỏ.
- `confidence_score`: mức tin cậy vào đề xuất/phân loại.

Hai giá trị này không giống nhau. Một khách hàng có churn probability cao nhưng
model vẫn có thể confidence thấp vì dữ liệu thiếu hoặc ngoài phân phối.

---

## 5. Routing và hard policy

### 5.1 Thứ tự đúng

```python
def route_action(state: GraphState) -> str:
    action = state["proposed_action"]
    confidence = state["confidence_score"]

    if action == "increase_credit_limit":
        return "execute_high_risk_action"

    if action == "send_email" and confidence >= 0.85:
        return "execute_low_risk_action"

    return "execute_high_risk_action"
```

Hard rule phải được đánh giá trước threshold.

| Action | Confidence | Route |
|---|---:|---|
| `increase_credit_limit` | `0.99` | Human review |
| `increase_credit_limit` | `0.50` | Human review |
| `send_email` | `0.90` | Auto-execute |
| `send_email` | `0.82` | Human review |

### 5.2 Vì sao không tin hoàn toàn confidence của LLM?

LLM self-confidence thường không được calibrate. Model có thể trả `0.95` nhưng
vẫn sai vì hallucination, dữ liệu cũ hoặc hiểu sai input. Production nên:

- So sánh score với ground truth.
- Đo Brier score, ECE và reliability curve.
- Dùng Platt scaling hoặc isotonic regression.
- Kết hợp data-quality score.
- Giữ hard rule độc lập với model.

---

## 6. Checkpoint, thread_id và interrupt

### 6.1 Compile graph

```python
from langgraph.checkpoint.memory import MemorySaver

memory = MemorySaver()
graph = builder.compile(
    checkpointer=memory,
    interrupt_before=["execute_high_risk_action"],
)
```

`interrupt_before` bảo đảm high-risk node chưa chạy trước khi reviewer quyết định.

### 6.2 thread_id

Mỗi workflow cần định danh riêng:

```python
config = {
    "configurable": {
        "thread_id": "customer-001-review-2026-08-29"
    }
}
```

Cùng một `thread_id` phải được dùng cho:

- `graph.invoke(initial_state, config)`
- `graph.get_state(config)`
- `graph.update_state(config, update)`
- `graph.invoke(None, config)`

Đổi `thread_id` giữa chừng đồng nghĩa mở một workflow/checkpoint khác.

### 6.3 Vòng đời interrupt/resume

```mermaid
sequenceDiagram
    participant UI as Streamlit
    participant G as LangGraph
    participant C as Checkpointer
    participant H as Human

    UI->>G: invoke(initial_state, config)
    G->>C: save checkpoint
    G-->>UI: pending before high-risk node
    UI->>G: get_state(config)
    G-->>UI: proposed action + reasoning
    H->>UI: Approve / Reject / Edit
    UI->>G: update_state(config, decision)
    G->>C: save updated checkpoint
    UI->>G: invoke(None, config)
    G->>G: execute_high_risk_action
    G-->>UI: completed state
```

### 6.4 MemorySaver có giới hạn gì?

`MemorySaver` chỉ nằm trong RAM của process:

- Restart app có thể mất checkpoint.
- Không phù hợp nhiều instance/server.
- Phù hợp lab, prototype và unit test.

Production nên dùng checkpointer bền vững như PostgreSQL-backed storage.

---

## 7. Thiết kế execution nodes

### 7.1 Low-risk node

Node low-risk chỉ chạy khi router đã cho phép:

```python
def execute_low_risk_action(state: GraphState) -> dict:
    # Thực thi send_email hoặc mock side effect.
    return {"status": "auto_executed"}
```

### 7.2 High-risk node

```python
def execute_high_risk_action(state: GraphState) -> dict:
    decision = state["human_decision"]

    if decision == "approve":
        return {"status": "human_approved_executed"}

    if decision == "reject":
        return {"status": "rejected"}

    if decision == "edit":
        edited_action = state["edited_action"]
        return {
            "proposed_action": edited_action,
            "status": "human_edited_executed",
        }

    raise ValueError("Human decision is required")
```

Node phải validate lại decision. Không nên tin rằng UI là hàng rào bảo mật duy
nhất vì request phía client có thể bị sửa.

---

## 8. Kiến trúc Streamlit approval interface

### 8.1 Hiểu cơ chế rerun

Streamlit chạy lại file từ đầu sau mỗi interaction. Biến Python thông thường sẽ
được tạo lại. Vì vậy compiled graph cần được giữ trong session:

```python
if "workflow_graph" not in st.session_state:
    st.session_state.workflow_graph = build_workflow()

graph = st.session_state.workflow_graph
```

`st.session_state` là per-user/per-tab nhưng vẫn tạm thời. Audit bền vững không
nên chỉ lưu ở session state.

### 8.2 Luồng xử lý UI

```python
# 1. Start
graph.invoke(initial_state, config)

# 2. Read pending checkpoint
snapshot = graph.get_state(config)
state = snapshot.values

# 3. Human decision
graph.update_state(
    config,
    {
        "human_decision": "approve",
        "reviewer_id": "operator_01",
    },
)

# 4. Resume
graph.invoke(None, config)
```

Action card nên hiển thị:

- Customer ID.
- Proposed action.
- Confidence.
- Reasoning.
- Workflow status.
- Reviewer ID.
- Approve, Reject, Edit.

### 8.3 Nguyên tắc UI

- Dùng `st.form` để batch customer input.
- Dùng widget key ổn định.
- Dùng `st.container(border=True)` để nhóm action card.
- Dùng `st.container(horizontal=True)` cho nhóm button.
- Dùng `width="stretch"`, không dùng `use_container_width` đã deprecated.
- Validate reviewer ID và edited action ở backend trước khi resume.

---

## 9. Audit architecture

### 9.1 Lab architecture

```text
Node result
    |
    v
Pydantic AuditEntry validation
    |
    v
Read audit_log.json array
    |
    v
Append new entry
    |
    v
Write updated JSON array
```

Ưu điểm: đơn giản, dễ đọc và phù hợp demo.

Nhược điểm:

- Ghi đồng thời có thể gây race condition.
- File lớn dần và phải đọc/ghi toàn bộ.
- Khó query, phân quyền và retention.
- Không thực sự immutable.

### 9.2 Production architecture

```mermaid
flowchart LR
    G[LangGraph node] --> Q[Audit service / event queue]
    Q --> DB[(Append-only PostgreSQL table)]
    Q --> SIEM[Monitoring / SIEM]
    DB --> BI[Compliance dashboard]
```

Production audit nên có thêm:

- `event_id` duy nhất.
- `thread_id`/workflow ID.
- Input/output hash.
- Policy version và model version.
- Idempotency key.
- Actor role và authentication context.
- Timestamp do server tạo.

---

## 10. Kiến trúc thư mục khuyến nghị

### 10.1 Bản lab

```text
day27-hitl/
├── app.py
├── graph.py
├── models.py
├── audit_log.json
├── requirements.txt
└── README.md
```

### 10.2 Bản dễ mở rộng

```text
day27-hitl/
├── app.py                    # UI only
├── graph.py                  # Public exports
├── run_workflow.py           # CLI demo
├── src/
│   ├── models.py             # State + schemas
│   ├── workflow.py           # Nodes + routing + compile
│   ├── audit.py              # Audit repository
│   ├── policies.py           # Hard rules
│   └── providers/
│       ├── base.py           # Reasoning interface
│       ├── mock.py           # Deterministic provider
│       └── llm.py            # Optional real LLM
├── tests/
│   ├── test_routing.py
│   ├── test_interrupt.py
│   └── test_audit.py
└── README.md
```

Business logic không nên phụ thuộc Streamlit. Nhờ vậy có thể test workflow mà
không cần mở browser.

---

## 11. Chiến lược kiểm thử

### 11.1 Unit tests

Kiểm tra node contract:

- Có đủ `proposed_action`, `confidence_score`, `reasoning`.
- Confidence nằm trong `[0, 1]`.
- Approve, Reject, Edit tạo status đúng.

### 11.2 Routing table tests

```python
def test_hard_rule_wins_over_confidence():
    state = {
        "proposed_action": "increase_credit_limit",
        "confidence_score": 0.99,
    }
    assert route_action(state) == "execute_high_risk_action"
```

Nên dùng parameterized test cho các giá trị biên: `0.84`, `0.85`, `0.86`.

### 11.3 Interrupt test

Sau lần invoke đầu:

- `snapshot.next == ("execute_high_risk_action",)`.
- Status vẫn là `evaluated`.
- Customer data còn nguyên.
- Chưa có audit `approve/reject/edit`.

Sau update + resume:

- `snapshot.next == ()`.
- Status phản ánh decision.
- Audit có reviewer ID.

### 11.4 Audit append test

Ghi hai entry liên tiếp và kiểm tra:

- File có hai object.
- Entry đầu không bị mất.
- Mỗi object có đúng schema.

---

## 12. Các lỗi tư duy thường gặp

| Sai lầm | Hậu quả | Cách sửa |
|---|---|---|
| So threshold trước hard rule | High-risk có thể auto-run | Policy check luôn đứng đầu router |
| Không dùng checkpointer | Mất state khi dừng | Compile với `MemorySaver` hoặc persistent saver |
| Đổi `thread_id` khi resume | Không tìm thấy pending state | Giữ cùng config xuyên suốt workflow |
| Chỉ gọi `update_state` | Graph vẫn pending | Gọi tiếp `invoke(None, config)` |
| Tạo graph lại mỗi Streamlit rerun | Mất MemorySaver checkpoint | Lưu compiled graph trong session state |
| Chỉ validate ở UI | Client có thể gửi dữ liệu giả | Validate lại trong execution node |
| Tin LLM confidence tuyệt đối | Quyết định sai nhưng rất tự tin | Calibration + hard policy + data quality |
| Ghi đè audit JSON bằng object mới | Mất lịch sử | Đọc list cũ, append, ghi list mới |
| Gọi side effect trước interrupt | Human review trở nên vô nghĩa | Interrupt trước execution node |

---

## 13. Lộ trình học đề xuất

### Giai đoạn 1 — Không dùng LLM

1. Viết `GraphState` và `AuditEntry`.
2. Mock `evaluate_customer`.
3. Viết `route_action` và test bảng routing.
4. Compile graph với `MemorySaver`.
5. Test interrupt/resume bằng CLI.

### Giai đoạn 2 — Thêm Streamlit

1. Form nhập customer data.
2. Lưu graph và thread ID trong session state.
3. Hiển thị pending state.
4. Thêm Approve/Reject/Edit.
5. Hiển thị audit trail.

### Giai đoạn 3 — Nâng cấp production thinking

1. Thay JSON bằng PostgreSQL.
2. Thay MemorySaver bằng persistent checkpointer.
3. Thêm authentication và reviewer roles.
4. Thêm idempotency cho action executor.
5. Thêm model/policy version vào audit.
6. Thêm queue và SLA để giảm alert fatigue.

---

## 14. Master prompt để tạo dự án

Copy prompt dưới đây cho AI coding assistant. Nên gửi nguyên khối, sau đó review
từng file thay vì chấp nhận code mà không đọc.

```text
Bạn là senior Python engineer chuyên LangGraph và Human-in-the-Loop.

Hãy xây dựng từ đầu một project Python 3.10+ tên Day27-HITL để đánh giá churn
risk và kiểm soát action bằng human review.

MỤC TIÊU NGHIỆP VỤ
- Nhận customer_id, Total Operating Income và churn_probability.
- Node evaluate_customer đề xuất một trong hai action:
  1. send_email: low-risk.
  2. increase_credit_limit: high-risk.
- Node phải trả proposed_action, confidence_score trong [0, 1] và reasoning.
- Không bắt buộc LLM/API key. Mặc định dùng deterministic mock reasoning để test
  ổn định. Tách kiến trúc để sau này có thể thay bằng LLM provider.

STATE VÀ SCHEMA
- Tạo GraphState kế thừa TypedDict, tối thiểu có:
  customer_id, proposed_action, confidence_score, reasoning, human_decision.
- Tạo Pydantic AuditEntry có:
  timestamp, agent_id, action, confidence, reviewer_id, decision.

ROUTING BẮT BUỘC
- Hard rule phải được kiểm tra trước confidence:
  increase_credit_limit luôn route tới execute_high_risk_action, kể cả confidence
  bằng 0.99.
- send_email với confidence >= 0.85 route tới execute_low_risk_action.
- Mọi confidence < 0.85 route tới execute_high_risk_action.

LANGGRAPH
- Dùng StateGraph, START và END.
- Có public functions:
  evaluate_customer, route_action, execute_low_risk_action,
  execute_high_risk_action, build_workflow.
- Compile đúng cấu hình:
  memory = MemorySaver()
  graph = builder.compile(
      checkpointer=memory,
      interrupt_before=["execute_high_risk_action"],
  )
- Mọi invoke/get_state/update_state/resume phải dùng cùng thread_id.

HUMAN DECISIONS
- Approve: thực thi action đề xuất.
- Reject: hủy action và kết thúc.
- Edit: yêu cầu edited_action khác rỗng rồi thực thi phiên bản sửa.
- Execution node phải validate decision và reviewer_id ở backend.

STREAMLIT
- Tạo app.py với form nhập customer data.
- Lưu compiled graph trong st.session_state để không mất MemorySaver qua rerun.
- Đọc pending state bằng graph.get_state(config).
- Hiển thị action card gồm Customer ID, action, confidence, reasoning và status.
- Có Reviewer ID và ba nút Approve, Reject, Edit.
- Khi quyết định:
  graph.update_state(config, update)
  graph.invoke(None, config)
- Dùng API Streamlit hiện đại: width="stretch", native components, widget keys
  ổn định; không dùng use_container_width hoặc custom CSS không cần thiết.

AUDIT
- Ghi audit_log.json dưới dạng JSON array.
- Mỗi đề xuất và quyết định phải append entry mới, không làm mất lịch sử.
- Ghi đủ timestamp, agent_id, action, confidence, reviewer_id, decision.
- Tách AuditStore khỏi UI và workflow business logic.

CẤU TRÚC
- app.py: Streamlit UI.
- graph.py: public exports/compiled graph.
- models.py: public schema exports.
- src/models.py, src/workflow.py, src/audit.py: business logic.
- run_workflow.py: CLI demo không cần Streamlit.
- tests/: pytest cho routing, interrupt/resume và audit append.
- requirements.txt, .gitignore và README.md.

TEST ACCEPTANCE CRITERIA
1. increase_credit_limit + confidence 0.99 -> high-risk/human review.
2. send_email + confidence 0.90 -> low-risk/auto-execute.
3. send_email + confidence 0.82 -> high-risk/human review.
4. High-risk invoke đầu dừng trước execution node và giữ nguyên state.
5. Approve, Reject, Edit đều resume thành công và được audit.
6. Audit append không ghi đè entry cũ.
7. Không có API key, token, password, private key hoặc .env thật trong repo.

README PHẢI CÓ
- Cách cài dependency.
- Cách chạy CLI workflow.
- Cách chạy Streamlit.
- Confidence threshold 0.85.
- Hard policy rule.
- Hướng dẫn Approve/Reject/Edit.
- Vị trí audit_log.json.

CÁCH LÀM VIỆC
- Trước tiên đề xuất cấu trúc file ngắn gọn.
- Sau đó tạo code hoàn chỉnh, không để placeholder TODO.
- Giữ business logic độc lập với Streamlit để test được.
- Chạy pytest và báo kết quả.
- Nếu API LangGraph/Streamlit khác theo version cài đặt, kiểm tra docs của version
  thực tế trước khi sửa.
- Không push GitHub và không tạo external resource nếu chưa được cho phép.
```

---

## 15. Các prompt nối tiếp hữu ích

### Prompt review kiến trúc

```text
Hãy review project theo góc nhìn safety engineer. Kiểm tra hard policy có thể bị
bypass không, side effect có chạy trước interrupt không, thread_id có được giữ
nhất quán không, và audit có mất lịch sử không. Chỉ ra bằng file/line và đề xuất
test tái hiện cho mỗi vấn đề.
```

### Prompt viết test

```text
Hãy bổ sung pytest theo bảng quyết định routing, đặc biệt các boundary 0.84, 0.85,
0.86; kiểm tra pending checkpoint trước high-risk node; kiểm tra state trước/sau
update_state; và kiểm tra audit append cho Approve, Reject, Edit.
```

### Prompt nâng cấp dùng LLM

```text
Giữ nguyên public node contracts và routing. Tạo ReasoningProvider protocol với
MockReasoningProvider mặc định và một optional LLMReasoningProvider. Parse output
qua Pydantic, không để text tự do điều khiển executor, không hardcode credential,
và giữ toàn bộ test hiện tại chạy được mà không cần network/API key.
```

### Prompt nâng cấp production

```text
Đề xuất migration từ MemorySaver + audit_log.json sang persistent checkpointer
và PostgreSQL append-only audit. Bổ sung idempotency key, workflow_id, policy/model
version, concurrency handling, authentication/authorization và migration plan.
Chưa triển khai cho tới khi phân tích trade-off và schema được duyệt.
```

---

## 16. Checklist tự đánh giá trước khi hoàn thành

- [ ] Hiểu khác nhau giữa churn probability và confidence.
- [ ] Hard policy đứng trước confidence threshold.
- [ ] Graph có checkpointer.
- [ ] High-risk node bị interrupt trước khi chạy.
- [ ] Pending state giữ đủ customer/action/reasoning.
- [ ] Cùng một thread ID được dùng khi resume.
- [ ] UI gọi cả `update_state` và `invoke(None, config)`.
- [ ] Approve, Reject, Edit được validate ở backend.
- [ ] Audit append và không mất entry cũ.
- [ ] Business logic không phụ thuộc Streamlit.
- [ ] Có test cho threshold boundary và hard-rule override.
- [ ] Không commit secrets hoặc môi trường ảo.

Khi có thể giải thích được lý do của từng mục trên mà không nhìn code, người học
đã nắm được phần cốt lõi của một agent workflow Human-in-the-Loop an toàn.
