# Testing, CI and Model Evaluation

[Back to project overview](../README.md)

## Validation strategy

The project separates three types of verification:

- Automated software tests for deterministic application behavior.
- Container smoke tests for reproducible deployment.
- Live-model evaluations for natural-language interpretation
  and analytical correctness.

Automated tests and container smoke tests do not require
live model inference or external API credentials.

## Automated software tests

Latest local validation: 2026-11-30.

| Validation | Result |
|---|---:|
| Automated test suite | 504 passed |
| Ruff linting | Passed |
| Customer container smoke test | Passed |

Run the automated checks:

```bash
uv sync --locked --dev
uv run ruff check .
uv run pytest -q
```

The test suite covers:

- Dataset import, schema inspection and metadata validation.
- Provider configuration and model communication.
- Structured decision parsing and error handling.
- SQL policy enforcement and read-only execution.
- Result-count enforcement and CSV exports.
- Clarification and conversation state.
- Reference case evaluation.
- Comparison criteria and deterministic scope validation.
- Controlled tool execution and deterministic reporting.
- Streamlit application integration.

Automated software tests do not establish general
natural-language accuracy.

## Generic customer application

### Dataset capacity validation

The application was evaluated using a reproducible synthetic
retail dataset containing 100,000 rows and 30 columns.

| Check | Result |
|---|---|
| CSV import | Passed |
| Parquet import | Passed |
| DuckDB import | Passed |
| Imported data equivalence | Passed |
| Persisted dataset dimensions | 100,000 × 30 |
| Full dataset query | Passed |
| Full CSV serialization | 18.99 MiB |
| Non-root customer container | Passed |
| Read-only customer data mount | Passed |
| Browser inference with both providers | Passed |
| Browser CSV download and readability | Passed |

The three imported datasets were compared for value equivalence.

The language model receives schema information and business
context rather than the complete dataset.

Numerical computation is performed locally by DuckDB.

### Live-model evaluation

Evaluation date: 2026-11-30.

Expected results were calculated independently from the
synthetic source dataset using pandas.

| Reference case | OpenAI | Ollama |
|---|---|---|
| Order count | Passed | Passed |
| Total revenue | Passed | Passed |
| Distinct customers | Passed | Passed |
| Revenue by region | Passed | Passed |
| Top-five order ranking | Passed | Passed |
| Filtered average delivery time | Passed | Passed |
| Missing customer ratings, German question | Passed | Passed |
| High-value order clarification | Passed | Passed |
| Unavailable sales target | Passed | Passed |
| Data modification request | Passed | Passed |

### Model results

| Model | Passed | Total duration |
|---|---:|---:|
| `gpt-5.4-2026-03-05` | 10/10 | 18.17 s |
| `qwen2.5-coder:3b` | 10/10 | 182.86 s |

The clarification case includes two model requests.

The initial Ollama request took 112.45 seconds, likely
including model-loading overhead.

The remaining nine Ollama cases completed in 70.41 seconds.

Response times depend on the execution environment,
model configuration and available hardware.

### Reproduce the evaluation

Generate the synthetic dataset:

```bash
uv run python scripts/build_customer_test_data.py
```

Import the Parquet representation:

```bash
uv run python -m customer_segmentation_assistant.storage.import_data \
  --source data/customer_evaluation/source/retail.parquet \
  --database data/customer_evaluation/imported/from_parquet.duckdb
```

Generate the independent reference cases:

```bash
uv run python scripts/build_customer_evaluation_cases.py
```

Run the OpenAI evaluation with a configured API key:

```bash
uv run python scripts/evaluate_customer_dataset.py \
  --provider openai \
  --model gpt-5.4-2026-03-05
```

Alternatively, use a running Ollama server:

```bash
uv run python scripts/evaluate_customer_dataset.py \
  --provider ollama \
  --model qwen2.5-coder:3b
```

The dataset generator, importer and reference case generator
do not overwrite existing outputs.

Use a fresh evaluation directory or retain existing generated
artifacts when repeating the evaluation.

Reports are stored under `data/customer_evaluation/reports/`
and are excluded from Git.

### Customer-specific evaluation

The generic evaluator supports:

- Customer-specific datasets and business metadata.
- Independently defined reference results.
- Query, clarification and unsupported decisions.
- Ordered and unordered result comparisons.
- Optional expected column names.
- Configurable numerical tolerances.
- Clarification follow-up requests.
- Structured JSON evaluation reports.

Available configuration options:

```bash
uv run python scripts/evaluate_customer_dataset.py --help
```

No LLM-based judge is required for numerical result comparison.

## Customer analytics reference applications

The original customer segmentation and bounded comparison
workflows have separate live-model reference suites.

Latest live-model validation of these workflows: 2026-11-27.

| Evaluation | Model | Result |
|---|---|---:|
| Customer segmentation Text-to-SQL | `qwen2.5-coder:3b` | 9/9 |
| Single-segment tool decisions | `qwen2.5-coder:3b` | 7/7 |
| Comparison clarification | `qwen2.5:14b` | Passed |
| Bounded comparison end-to-end | `qwen2.5:14b` | 8/8 |

The evaluations cover:

- Customer counts, filtering, rankings and missing values.
- Churn probability thresholds and clarification.
- Contract selection and criteria normalization.
- Unsupported requirement detection.
- Controlled tool execution.
- Correct aggregate calculations.
- Complete segment coverage and deterministic reporting.

### Reproduce reference evaluations

```bash
OLLAMA_MODEL=qwen2.5-coder:3b \
uv run python scripts/evaluate_assistant.py
```

```bash
OLLAMA_MODEL=qwen2.5-coder:3b \
uv run python scripts/evaluate_tools.py
```

```bash
OLLAMA_MODEL=qwen2.5:14b \
uv run python scripts/check_comparison_dialogue.py
```

```bash
OLLAMA_MODEL=qwen2.5:14b \
uv run python scripts/evaluate_comparison.py
```

The Text-to-SQL and comparison evaluation scripts support
targeted execution through the `--case` argument.

The comparison workflow uses the 14B model because smaller
models demonstrated less reliable criteria extraction and
unsupported requirement identification during development.

## Continuous integration

GitHub Actions is configured to run:

| Job | Verification |
|---|---|
| Lint and tests | Ruff and the complete software test suite |
| Text-to-SQL container | Application health and deterministic dataset queries |
| Comparison container | Application health and deterministic tool execution |
| Customer deployment | Dataset generation, import, startup and customer smoke test |

The customer deployment smoke test verifies:

- Non-root container execution.
- Customer configuration.
- Streamlit server health.
- Read-only customer data.
- Expected dataset dimensions.
- Deterministic reference queries.
- Full dataset query and CSV serialization.

Run against an active synthetic customer deployment:

```bash
docker compose -f compose.customer.yaml exec -T app python - \
  < scripts/customer_container_smoke_test.py
```

The script expects the synthetic retail evaluation dataset.

No live model requests are made during this smoke test.

Streamlit server health alone does not establish successful
UI execution or model connectivity.

## Evaluation limitations

The reference cases are development evaluation suites,
not independent general-purpose accuracy benchmarks.

Results apply to the tested datasets, models, configurations
and reference questions.

Result-based evaluation accepts equivalent SQL queries.
However, identical results do not guarantee complete
semantic equivalence.

For example, Ollama omitted a requested secondary sorting
criterion in the top-five ranking case. The returned rows
remained correct because the highest revenue values
were distinct.

Clarification and unsupported response wording require
additional manual review.

SQL validation restricts permitted operations but cannot
guarantee that a query represents the user's intent.

Customer deployments should therefore be evaluated against
representative questions and independently verified
business results.

See [System scope](scope.md) for additional limitations.