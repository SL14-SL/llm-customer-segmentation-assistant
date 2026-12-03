# Architecture and implementation

[Back to project overview](../README.md)

## Architecture

### Docker deployment


```mermaid
flowchart TD
    U["User"]

    U --> A["Text-to-SQL Assistant<br/>localhost:8502"]
    U --> B["Segment Comparison<br/>localhost:8503"]

    A -->|"3B model"| O["Shared Ollama Server"]
    B -->|"14B model"| O

    A --> D1[("DuckDB<br/>300 Synthetic Customers")]
    B --> D2[("DuckDB<br/>6 Synthetic Customers")]

    O --> V1[("Persistent Model Volume")]
    D1 --> V2[("Persistent Demo Volume")]
    D2 --> V3[("Persistent Comparison Volume")]

    M1["Text-to-SQL Model Initialization"] --> O
    M2["Comparison Model Initialization"] --> O
    M1 -.-> M2

    classDef infrastructure fill:#E8F0ED,stroke:#8BA99E,color:#123B35
    classDef automation fill:#D8F3E8,stroke:#00866E,color:#123B35

    class U,O,D1,D2,V1,V2,V3 infrastructure
    class A,B,M1,M2 automation

    linkStyle default stroke:#8BA99E,stroke-width:1.5px
```


Both applications use the same project image configuration and
share the Ollama server.

Their datasets are stored separately in persistent volumes.

Two sequential model initialization services download the
configured language models before the dependent applications start.

Both models are stored in the same persistent Ollama volume.
The applications can select different models independently.

### Generic customer deployment


```mermaid
flowchart TD
    S["CSV / Parquet / DuckDB"] --> P["Prepare Container"]
    P --> D[("Imported DuckDB Dataset")]
    M["Optional Business Metadata"] --> A["Application Container"]
    D -->|"Read-only Access"| A
    U["Local User"] --> A
    A --> O["OpenAI or Ollama"]
    A --> R["SQL, Result Table and CSV"]

    classDef infrastructure fill:#E8F0ED,stroke:#8BA99E,color:#123B35
    classDef automation fill:#D8F3E8,stroke:#00866E,color:#123B35
    classDef success fill:#00866E,stroke:#006B58,color:#FFFFFF

    class S,D,M,U,O infrastructure
    class P,A automation
    class R success

    linkStyle default stroke:#8BA99E,stroke-width:1.5px
```


The customer deployment uses a separate `compose.customer.yaml`
configuration.

The prepare container imports a single source table or view into
a physical DuckDB table named `dataset`. It runs without network access.

The application runs as a non-root user and accesses the customer
directory through a read-only mount.

OpenAI and Ollama are supported as alternative generation providers.
The selected provider is configured explicitly.

Unlike the reference deployment, the customer configuration does
not start its own Ollama server.

### Text-to-SQL execution flow


```mermaid
flowchart TD
    A["User Question"] --> P["Structured Decision Generation"]
    M["Dataset Schema and Business Metadata"] --> P
    P --> B["Selected Generation Provider"]
    B --> C{"Validated Decision"}

    C -->|Clarification| D["Ask for Missing Criteria"]
    D --> P

    C -->|Unsupported| E["Explain Unsupported Requirement"]

    C -->|Query| F["SQL Policy Validation"]
    F --> G["Read-only DuckDB Query"]
    G --> H["Table and Optional CSV Download"]

    classDef infrastructure fill:#E8F0ED,stroke:#8BA99E,color:#123B35
    classDef automation fill:#D8F3E8,stroke:#00866E,color:#123B35
    classDef success fill:#00866E,stroke:#006B58,color:#FFFFFF
    classDef terracotta fill:#F3E2DC,stroke:#BF735F,color:#633C32
    classDef pending fill:#FFF2D6,stroke:#C9A04A,color:#70591E

    class A,M,B infrastructure
    class P,C,F,G automation
    class D pending
    class E terracotta
    class H success

    linkStyle default stroke:#8BA99E,stroke-width:1.5px
```


The language model interprets the user's request and proposes
a structured decision.

Python validates the decision and generated SQL before DuckDB
executes the query.

The model does not calculate the returned metrics or generate
customer result rows.

Dataset rows and query result tables are processed locally
and are not included in generation prompts.

In customer mode, the provider receives the question,
clarification context, dataset schema and optional business metadata.

Both providers use the same downstream decision validation,
SQL policy and result execution logic.

#### Decision types

| Decision | Behavior |
| --- | --- |
| `query` | Validate and execute generated SQL |
| `clarification` | Request missing criteria |
| `unsupported` | Explain unavailable data or unsupported capabilities |

### Bounded comparison execution flow


```mermaid
flowchart TD
    A["User Message"] --> S["Deterministic Scope Guard"]

    S -->|Known Unsupported Requirement| X["Explain Unsupported Requirement"]
    S -->|No Known Violation| B["Model Extracts Criteria and Requirements"]

    B --> C["Python Validates and Normalizes Criteria"]
    C --> D{"Decision"}

    D -->|Unsupported| X
    D -->|Clarification| E["Ask for Missing Criteria"]
    E --> A

    D -->|Comparison| F["User Reviews Filters"]
    F --> G["User Starts Comparison"]

    G --> H["Model Selects Permitted Action"]
    H --> I{"Action"}

    I -->|Tool Call| J["Validate and Query One Segment"]
    J --> K["Return Computed Aggregate Observation"]
    K --> H

    I -->|Finish| L["Verify Complete Segment Coverage"]
    L --> M["Render Deterministic Report"]
    M --> N["Optional JSON Download"]

    X --> R["Start a New Comparison"]
    R --> A

    classDef infrastructure fill:#E8F0ED,stroke:#8BA99E,color:#123B35
    classDef automation fill:#D8F3E8,stroke:#00866E,color:#123B35
    classDef success fill:#00866E,stroke:#006B58,color:#FFFFFF
    classDef terracotta fill:#F3E2DC,stroke:#BF735F,color:#633C32
    classDef pending fill:#FFF2D6,stroke:#C9A04A,color:#70591E

    class A,R infrastructure
    class S,B,C,D,G,H,I,J,K,L automation
    class E,F pending
    class X terracotta
    class M,N success

    linkStyle default stroke:#8BA99E,stroke-width:1.5px
```


The comparison workflow separates language understanding from
scope validation, data access, execution control and numerical
computation.

| Responsibility | Implementation |
| --- | --- |
| Detect known unsupported requirements | Deterministic Python scope guard |
| Interpret natural language | LLM |
| Extract comparison criteria | LLM |
| Identify additional unsupported requirements | LLM |
| Validate and normalize probability thresholds | Python |
| Retain conversation criteria | Python |
| Confirm recognized comparison criteria | User |
| Select a permitted next action | LLM |
| Restrict available actions | Python |
| Execute aggregate queries | DuckDB |
| Verify execution completeness | Python |
| Generate the final report | Python |

The scope guard checks both initial requests and clarification
answers before model-based extraction.

Known unsupported requirements can therefore be rejected without
model inference or database queries.

The model additionally identifies unsupported requirements that
are not covered by the deterministic rules.

Extracted probability thresholds are validated and rounded to
12 decimal places to remove numerical artifacts such as
`0.7000000000000001` instead of `0.7`.

This normalization also prevents equivalent thresholds from
being interpreted as different comparison conditions.

The scope guard provides an additional validation layer, not
a complete natural-language verification system.

The model receives computed aggregate observations after each
tool call. It does not receive individual customer rows in
the comparison loop.

#### Controlled tool execution

Python restricts the available action schema according to
the current execution state:

- While segments remain, only a tool call for an outstanding
  contract is permitted.
- When all segments have been queried, only the completion
  signal is permitted.

Independent execution checks reject:

- Duplicate segment queries.
- Out-of-scope actions.
- Invalid tool arguments.
- Premature completion.
- Exceeded execution limits.

The interface permits at most four tool calls.

With this configuration, the loop permits at most five
planner calls, including completion.

Each model request uses the configurable `OLLAMA_TIMEOUT_SECONDS` network timeout (default: 180 seconds).
This is not a total workflow deadline.

#### Deterministic reporting

The final report is rendered by Python from computed
aggregate values.

An earlier free-text reporting experiment produced incorrect
comparisons and invented currency information. That experiment
is not used to generate comparison reports.

For this fixed comparison task, deterministic orchestration
could execute the same queries without model-based action
selection.

The model-selected query order does not provide an analytical
advantage. The purpose of this implementation is to demonstrate
controlled tool execution, state-dependent actions and
verifiable completion.

## Package structure

```text
src/customer_segmentation_assistant/
├── config.py
├── cli.py
├── llm/           # Ollama and OpenAI clients, error handling
├── text_to_sql/   # decisions, prompts, row limits, evaluation
├── comparison/    # request, scope, conversation, agent
├── segments/      # criteria, extraction, dispatch, tools
├── storage/       # database, SQL policy, import, schema, export
├── demo/          # text_to_sql, comparison
├── experiments/   # result_summary
└── ui/            # theme, deployment configuration
```

| Component | Responsibility |
| --- | --- |
| `config.py` | Shared model, endpoint and timeout configuration |
| `llm/client.py` | Structured Ollama generation; HTTP, timeout and response validation |
| `llm/openai_client.py` | OpenAI Structured Outputs, provider configuration and typed communication errors |
| `llm/exceptions.py`, `llm/error_messages.py` | Typed failures and actionable interface messages |
| `text_to_sql/assistant.py` | Structured decision generation, provider selection and result-limit enforcement |
| `text_to_sql/decisions.py` | Structured decision parsing and validation |
| `text_to_sql/prompts.py` | Customer segmentation prompt instructions |
| `text_to_sql/dataset_prompt.py` | Schema-driven prompts and customer-specific business context |
| `text_to_sql/row_limits.py` | Explicit result-count enforcement |
| `text_to_sql/evaluation.py` | Reference case execution and deterministic result comparison |
| `comparison/request.py`, `scope.py` | Extraction, normalization and known unsupported requirement checks |
| `comparison/conversation.py`, `agent.py` | Criteria state, bounded execution and deterministic reports |
| `segments/criteria.py` | Shared contract and probability validation; no database or model dependencies |
| `segments/extraction.py`, `conversation.py` | Single-segment extraction and clarification |
| `segments/dispatch.py`, `tools.py` | Allowlisted tool dispatch and parameterized aggregates |
| `storage/import_data.py` | CSV, Parquet and DuckDB import with dataset size validation |
| `storage/schema.py` | Dataset inspection and business metadata validation |
| `storage/database.py` | Read-only database access and query execution |
| `storage/sql_policy.py` | SQL parsing and permitted-operation validation |
| `storage/export.py` | Query result exports |
| `demo/` | Reproducible synthetic datasets |
| `experiments/result_summary.py` | Isolated model-written explanation experiment, not used in either UI report |
| `ui/config.py` | Demo and customer mode configuration |
| `ui/theme.py` | Shared visual styling |

Both root Streamlit entrypoints and the CLI use the same
application package.

The Text-to-SQL web application supports Ollama and OpenAI.
The comparison workflow and original CLI retain their
Ollama-based execution paths.

Provider clients validate responses and expose typed
communication errors. Automatic retries and provider fallback
are not performed.

Model-extracted probabilities are rounded to 12 decimal places after validation. Direct analytical tool arguments retain their numerical precision. The shared criteria module has no model or database dependencies.

## Repository organization

### Application

- `streamlit_app.py`, `streamlit_agent_demo.py`: web entrypoints.
- `.streamlit/config.toml`: native theme settings.

### Deployment and configuration

- `Dockerfile`: shared application image.
- `compose.yaml`: reference application deployment.
- `compose.customer.yaml`: isolated customer deployment.
- `.env.example`: customer deployment configuration template.

### Data generation and evaluation

- `scripts/build_customer_test_data.py`: reproducible synthetic capacity dataset.
- `scripts/build_customer_evaluation_cases.py`: independent reference results.
- `scripts/evaluate_customer_dataset.py`: generic customer evaluation.
- `evaluation/`, `scripts/evaluate_*.py`, `scripts/check_comparison_dialogue.py`: reference application model evaluations.

### Testing and continuous integration

- `tests/unit/`, `tests/integration/`, `tests/integration/ui/`: software verification.
- `scripts/smoke/`: reusable model-free reference deployment checks.
- `scripts/customer_container_smoke_test.py`: model-free customer deployment verification.
- `.github/workflows/ci.yml`: CI orchestration.

### Documentation

- `docs/`: documentation, screenshots and case studies.
