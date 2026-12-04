
# Text-to-SQL & Customer Analytics Assistant

[![CI](https://github.com/SL14-SL/llm-customer-segmentation-assistant/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/SL14-SL/llm-customer-segmentation-assistant/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)

AI-powered analytics for structured business data with natural-language
questions, validated read-only SQL, and transparent, computed results.

The application supports customer-specific datasets, configurable business
definitions, OpenAI or local Ollama inference, and reproducible evaluation.

The repository also includes two customer analytics reference applications
demonstrating controlled SQL generation and bounded model-selected actions.

## Business Value

- **Accessible business analytics:** Explore structured business data
  using natural-language questions without writing SQL manually.
- **Reduced manual reporting:** Retrieve filtered records, rankings,
  and computed business metrics directly from the underlying dataset.
- **Transparent results:** Inspect generated SQL and download actual
  query results rather than relying on model-generated numerical answers.
- **Controlled data access:** Restrict database operations to validated,
  read-only queries and explicitly supported analytical capabilities.
- **Flexible deployment:** Select local Ollama inference or OpenAI
  according to infrastructure and data privacy requirements.

## Application Preview

![Generic Text-to-SQL assistant with regional revenue aggregation](docs/images/text-to-sql-overview.png)

The assistant translates natural-language questions into validated SQL.
DuckDB performs the actual numerical computation, while the interface
provides inspectable queries and downloadable results.

### Case Studies

- [English Case Study (PDF)](docs/llm_customer_segmentation_case_study_en.pdf)
- [Deutsche Case Study (PDF)](docs/llm_customer_segmentation_case_study_de.pdf)

The case studies describe the generic Text-to-SQL assistant,
its controlled execution, customer deployment, and validation results.

## Features

### Data Integration

- CSV, Parquet, and DuckDB data import.
- One table or view with up to 100,000 rows and 30 columns.
- Dynamic schema inspection.
- Configurable business metadata and metric definitions.

### Natural-Language Analytics

- English and German questions.
- Filtering, sorting, rankings, and aggregations.
- Clarification of ambiguous requirements.
- OpenAI Structured Outputs or local Ollama inference.
- Inspectable SQL, result tables, and CSV downloads.

### Controlled Execution

- Structured model decisions and SQL validation.
- Read-only database access.
- Restricted analytical operations.
- Bounded tool execution and deterministic comparison reports.
- Explicit user confirmation for segment comparisons.

### Deployment and Quality Assurance

- Reproducible synthetic datasets.
- Isolated, non-root customer containers.
- Read-only customer data mounts.
- Automated software tests and container smoke tests.
- Reference evaluations with independently calculated expected results.

## Applications

### 1. Generic Data Assistant

Explore customer-specific structured datasets without writing SQL manually.

Example questions:

```text
What is the total revenue?
How many unique customers are there?
Show the top 5 orders by revenue.
Wie hoch ist der Gesamtumsatz je Region?
```

The assistant uses the imported dataset schema and optional business
metadata to generate structured query, clarification, or unsupported
decisions.

DuckDB performs the actual numerical computation.

Additional examples:

- [Rankings and selected output columns](docs/images/text-to-sql-ranking.png)
- [Clarification of ambiguous business requirements](docs/images/text-to-sql-clarification.png)
- [Unsupported requests and data access boundaries](docs/images/text-to-sql-data-boundaries.png)
- [Full dataset query with 100,000 rows](docs/images/text-to-sql-capacity.png)

Customer deployments use a separate Docker Compose configuration with
read-only data access and an explicitly selected generation provider.

### 2. Customer Segmentation

Explore customer segments and predicted churn probabilities using validated
Text-to-SQL queries.

```text
What is the average churn probability for each contract type?
```

![Customer segmentation query](docs/images/customer-segmentation-query.png)

Generated SQL remains visible and results can be downloaded as CSV.
Ambiguous risk thresholds trigger clarification requests.

The screenshot uses the original scored development dataset.

### 3. Bounded Segment Comparison

Compare customer groups using confirmed criteria, restricted tool calls,
and deterministic reports.

```text
Compare monthly and annual contracts with a minimum churn probability of 70%.
```

![Customer segment comparison](docs/images/customer-segmentation-comparison.png)

The model extracts criteria and selects permitted actions.
Python validates scope, controls execution, and computes the final report.

The comparison supports two or three contract types, one shared minimum
churn probability, and a fixed set of aggregate metrics.

It demonstrates controlled tool execution rather than autonomous analytics.

## Architecture

```mermaid
flowchart TD
    S["CSV / Parquet / DuckDB"] --> I["Dataset Import"]
    I --> D[("Local DuckDB")]
    D --> M["Schema and Business Metadata"]

    U["User Question"] --> A["Structured Decision Generation"]
    M --> A
    A --> P{"Generation Provider"}

    P -->|Local| O["Ollama"]
    P -->|API| OA["OpenAI"]

    O --> V{"Validated Decision"}
    OA --> V

    V -->|Query| Q["SQL Policy Validation"]
    V -->|Clarification| C["Ask for Missing Criteria"]
    V -->|Unsupported| X["Explain Unsupported Requirement"]

    C --> A

    Q --> E["Read-only SQL Execution"]
    D --> E
    E --> R["Result Table and CSV"]

    classDef infrastructure fill:#E8F0ED,stroke:#8BA99E,color:#123B35
    classDef automation fill:#D8F3E8,stroke:#00866E,color:#123B35
    classDef success fill:#00866E,stroke:#006B58,color:#FFFFFF
    classDef terracotta fill:#F3E2DC,stroke:#BF735F,color:#633C32
    classDef pending fill:#FFF2D6,stroke:#C9A04A,color:#70591E

    class S,D,U,O,OA infrastructure
    class I,M,A,P,V,Q,E automation
    class C pending
    class X terracotta
    class R success

    linkStyle default stroke:#8BA99E,stroke-width:1.5px
```

Language interpretation is separated from validation, data access,
and numerical computation.

Both Text-to-SQL providers use the same SQL policy.
Provider failures do not trigger automatic fallback.

The bounded comparison application uses a separate execution flow
with confirmed criteria and parameterized aggregate tools.

See [Architecture](docs/architecture.md) for deployment diagrams,
execution flows, and implementation details.

## Technology Stack

| Component | Technology |
|---|---|
| Application | Python 3.12 |
| Language Models | OpenAI Responses API, Ollama |
| User Interface | Streamlit |
| Analytical Database | DuckDB |
| SQL Validation | SQLGlot |
| Data Processing | pandas, PyArrow |
| Dependency Management | uv |
| Containerization | Docker, Docker Compose |
| Testing and Code Quality | pytest, Ruff |
| Continuous Integration | GitHub Actions |

## Validation Results

Latest local validation: 2026-11-30.

| Validation | Result |
|---|---:|
| Automated software tests | 504 passed |
| Maximum validated dataset size | 100,000 × 30 |
| CSV, Parquet, and DuckDB imports | All passed |
| Imported data equivalence | Passed |
| OpenAI GPT-5.4 evaluation | 10/10 |
| Ollama Qwen2.5-Coder 3B evaluation | 10/10 |
| Full dataset CSV serialization | 18.99 MiB |
| Non-root customer deployment | Passed |
| Read-only customer data mount | Passed |
| Container inference with both providers | Passed |
| Full dataset browser CSV download | Passed |

The model evaluations use ten reference cases with independently
calculated expected results on a synthetic retail dataset.

| Provider | Total evaluation duration |
|---|---:|
| OpenAI GPT-5.4 | 18.17 s |
| Ollama Qwen2.5-Coder 3B | 182.86 s |

The Ollama run includes a substantially longer initial request,
likely caused by model-loading overhead.

### Customer Analytics Reference Applications

Latest live-model validation: 2026-11-27.

| Evaluation | Result |
|---|---:|
| Customer segmentation Text-to-SQL | 9/9 |
| Single-segment tool decisions | 7/7 |
| Comparison clarification | Passed |
| Bounded comparison end-to-end | 8/8 |

These are development reference evaluations, not independent
general-purpose accuracy benchmarks.

See [Testing and Evaluation](docs/evaluation.md) for evaluation
methodology, reproducibility instructions, and known limitations.

## Quick Start

Run the two built-in customer analytics demos using Docker Compose
and synthetic datasets.

### Requirements

- Docker with Docker Compose.
- Internet access for initial image and model downloads.
- Sufficient memory and disk space.

The default models require approximately 11 GB of model storage.
The 14B comparison model also requires substantially more memory
and computation than the 3B Text-to-SQL model.

### Start the Demo

```bash
git clone https://github.com/SL14-SL/llm-customer-segmentation-assistant.git
cd llm-customer-segmentation-assistant
docker compose up --build -d
```

| Application | Open locally | Default model |
|---|---|---|
| Customer Segmentation | [localhost:8502](http://localhost:8502) | `qwen2.5-coder:3b` |
| Segment Comparison | [localhost:8503](http://localhost:8503) | `qwen2.5:14b` |

Both demos use local Ollama inference and synthetic datasets.
No external API key is required.

Check startup progress:

```bash
docker compose logs -f model-init comparison-model-init
docker compose ps -a
```

### Stop the Demo

```bash
docker compose down
```

Named volumes preserve downloaded models and databases.

See [Getting Started](docs/getting-started.md) for additional
demo configuration and local development options.

## Testing

Automated tests do not require live model inference.

```bash
uv sync --locked --dev
uv run ruff check .
uv run pytest -q
```

GitHub Actions runs automated software tests and deterministic
container smoke tests.

## Documentation

| Document | Contents |
|---|---|
| [Getting Started](docs/getting-started.md) | Demo installation and configuration |
| [Architecture](docs/architecture.md) | Execution flows and safeguards |
| [Usage](docs/usage.md) | Example requests and application usage |
| [Data](docs/data.md) | Supported datasets and import capabilities |
| [Evaluation](docs/evaluation.md) | Tests, CI, and reference evaluations |
| [System Scope](docs/scope.md) | Functional boundaries and limitations |

## Demo Scope

The project demonstrates controlled AI-assisted analytics
in a reproducible local environment.

| Component | Supported Scope |
|---|---|
| Source data | CSV, Parquet, DuckDB |
| Dataset dimensions | Up to 100,000 rows and 30 columns |
| Database access | Validated read-only SQL |
| Analytical scope | Restricted single-table queries |
| Generation | OpenAI or Ollama |
| Segment comparison | Bounded tool execution with fixed aggregate metrics |
| Deployment | Trusted local users |

### Privacy and Data Processing

- Dataset import and SQL execution run locally.
- Customer data is mounted read-only in customer deployments.
- Questions, clarification context, schema, and business metadata
  are transmitted to the selected generation provider.
- Individual dataset rows and query result tables are not included
  in generation prompts.
- Provider selection is explicit; automatic fallback is disabled.

### Current Limitations

- Multi-table joins, subqueries, and database writes are unsupported.
- Authentication, public hosting, and live database synchronization
  are not included.
- Generated SQL may misinterpret user intent and requires
  appropriate review.
- The synthetic customer datasets do not establish the predictive
  accuracy of an upstream churn model.

Customer-specific deployments require dataset assessment,
business configuration, and analytical quality validation.

See [System Scope](docs/scope.md) for detailed limitations
and production considerations.

## Related Projects

- [MLOps Churn Prediction](https://github.com/SL14-SL/mlops-churn-prediction) —
  Machine learning lifecycle management, churn prediction, and
  expected-value-based retention decisioning.
- [Customer Retention Automation](https://github.com/SL14-SL/customer-retention-automation) —
  Workflow orchestration, human approval, and controlled
  retention action processing.

## Usage

This repository is provided for portfolio, demonstration
and evaluation purposes.

Local execution for technical evaluation is permitted.

Commercial use, redistribution and incorporation into
third-party products require prior written permission,
except where otherwise permitted by applicable law
or existing license rights.
