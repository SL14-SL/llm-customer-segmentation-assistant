# Text-to-SQL & Customer Analytics Assistant

AI-powered analytics for structured business data with natural-language
questions, validated read-only SQL and transparent, computed results.

The application supports customer-specific datasets, configurable business
definitions, OpenAI or local Ollama inference and reproducible evaluation.

The repository also includes two customer analytics reference applications
demonstrating controlled SQL generation and bounded model-selected actions.

## Key capabilities

- CSV, Parquet and DuckDB data import.
- One table or view with up to 100,000 rows and 30 columns.
- Dynamic schema inspection and configurable business metadata.
- Natural-language filtering, sorting, rankings and aggregations.
- English and German questions.
- Clarification of ambiguous requirements.
- OpenAI Structured Outputs or local Ollama inference.
- Validated read-only SQL execution.
- Inspectable SQL, result tables and CSV downloads.
- Automated reference evaluation with independently defined expected results.
- Isolated, non-root Docker deployment.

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
metadata to generate structured query, clarification or unsupported decisions.

DuckDB performs the actual numerical computation.

![Generic Text-to-SQL assistant with regional revenue aggregation](docs/images/text-to-sql-overview.png)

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

Compare customer groups using confirmed criteria, restricted tool calls
and deterministic reports.

```text
Compare monthly and annual contracts with a minimum churn probability of 70%.
```

![Customer segment comparison](docs/images/customer-segmentation-comparison.png)

The model extracts criteria and selects permitted actions.
Python validates scope, controls execution and computes the final report.

The comparison supports two or three contract types, one shared minimum
churn probability and a fixed set of aggregate metrics.

It is not an autonomous analyst.

## Validation results

Latest local validation: 2026-11-30.

| Validation | Result |
|---|---:|
| Automated software tests | 504 passed |
| Maximum validated dataset size | 100,000 × 30 |
| CSV, Parquet and DuckDB imports | All passed |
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

These are development reference evaluations, not independent
general-purpose accuracy benchmarks.

See [Testing and evaluation](docs/evaluation.md).

## Quick start with Docker

Run both built-in customer analytics demos:

```bash
docker compose up --build -d
```

Requirements: Docker with Compose, internet access for initial downloads
and sufficient memory and disk space.

The default models require approximately 11 GB of model storage.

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

Stop the environment:

```bash
docker compose down
```

Named volumes preserve downloaded models and databases.

For local configuration and customer-specific datasets, see
[Getting started](docs/getting-started.md) and [Data](docs/data.md).

## Architecture

```mermaid
flowchart TD
    S[CSV / Parquet / DuckDB] --> I[Dataset import]
    I --> D[Local DuckDB]
    D --> M[Schema and business metadata]

    U[User question] --> A[Structured decision generation]
    M --> A
    A --> P[Provider selection]

    P --> O[Ollama]
    P --> OA[OpenAI]

    O --> V[Decision and SQL validation]
    OA --> V

    V --> E[Read-only SQL execution]
    D --> E
    E --> R[Result table and CSV]
```

Language interpretation is separated from validation, data access
and numerical computation.

Both Text-to-SQL providers use the same SQL policy.
Provider failures do not trigger automatic fallback.

The bounded comparison application uses a separate execution flow
with confirmed criteria and parameterized aggregate tools.

See [Architecture](docs/architecture.md).

## Technology stack

Python 3.12 · OpenAI Responses API · Ollama · Streamlit · DuckDB ·
SQLGlot · pandas · PyArrow · uv · Docker Compose · pytest · Ruff ·
GitHub Actions.

## Testing

Automated tests do not require live model inference.

```bash
uv sync --locked --dev
uv run ruff check .
uv run pytest -q
```

GitHub Actions runs automated software tests and deterministic
container smoke tests.

## Privacy and system boundaries

- Dataset import and SQL execution run locally.
- Customer data is mounted read-only.
- Questions, schema and business metadata are transmitted to the selected provider.
- Query result tables are not sent back to the generation model.
- Only a restricted single-table SQL subset is supported.
- Multi-table joins, subqueries and database writes are unsupported.
- Authentication, public hosting and live database synchronization are not included.
- Generated SQL may misinterpret user intent and requires appropriate review.

The application is intended for trusted local users.

See [System scope](docs/scope.md).

## Documentation

| Document | Contents |
|---|---|
| [Getting started](docs/getting-started.md) | Installation and configuration |
| [Architecture](docs/architecture.md) | Execution flows and safeguards |
| [Usage](docs/usage.md) | Example requests and application usage |
| [Data](docs/data.md) | Supported datasets and import |
| [Evaluation](docs/evaluation.md) | Tests, CI and reference evaluations |
| [System scope](docs/scope.md) | Functional boundaries and limitations |

## Case studies

- [English case study](docs/llm_customer_segmentation_case_study_en.pdf)
- [Deutsche Projektübersicht](docs/llm_customer_segmentation_case_study_de.pdf)

The existing case studies describe the original customer segmentation
application. The generic assistant extends this foundation to
customer-specific structured datasets.