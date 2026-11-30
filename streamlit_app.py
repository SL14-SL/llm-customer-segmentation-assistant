"""Local Text-to-SQL interface for demo and customer datasets."""

import os
from datetime import UTC, datetime
from time import perf_counter
from urllib.error import URLError

import duckdb
import streamlit as st

from customer_segmentation_assistant.config import DEFAULT_MODEL
from customer_segmentation_assistant.llm.error_messages import (
    format_ollama_error,
    format_openai_error,
)
from customer_segmentation_assistant.llm.exceptions import (
    OllamaError,
    OpenAIProviderError,
)
from customer_segmentation_assistant.llm.openai_client import (
    get_openai_model,
)
from customer_segmentation_assistant.storage.database import (
    DEFAULT_DATABASE,
    query_dataframe,
)
from customer_segmentation_assistant.storage.schema import inspect_dataset
from customer_segmentation_assistant.text_to_sql.assistant import (
    generate_decision,
)
from customer_segmentation_assistant.text_to_sql.decisions import (
    ClarificationDecision,
    UnsupportedDecision,
)
from customer_segmentation_assistant.ui.config import load_ui_config
from customer_segmentation_assistant.ui.theme import apply_ui_theme

MAX_CLARIFICATIONS = 3

DEMO_EXAMPLES = (
    "How many customers are in the dataset?",
    "Show the 5 customers with the highest churn probability.",
    "What is the average churn probability for each contract type?",
    "Show me high-risk customers.",
)

DEFAULT_CUSTOMER_EXAMPLES = (
    "How many records are in the dataset?",
    "Which columns contain missing values?",
)

st.set_page_config(
    page_title="Data Assistant",
    page_icon="💬",
    layout="wide",
)

apply_ui_theme()

try:
    ui_config = load_ui_config(DEFAULT_DATABASE)
    selected_model = (
        get_openai_model()
        if ui_config.provider == "openai"
        else DEFAULT_MODEL
    )

    provider_label = (
        "OpenAI"
        if ui_config.provider == "openai"
        else "Ollama"
    )

    if not ui_config.database.is_file():
        raise FileNotFoundError(
            f"Database not found: {ui_config.database}. "
            "Prepare the database before starting the application."
        )

    dataset_schema = (
        inspect_dataset(
            ui_config.database,
            ui_config.metadata_path,
        )
        if ui_config.is_customer
        else None
    )

except (
    OSError,
    ValueError,
    duckdb.Error,
    OpenAIProviderError,
) as error:
    st.error(f"Application configuration error: {error}")
    st.stop()


st.session_state.setdefault("messages", [])
st.session_state.setdefault("pending_context", [])
st.session_state.setdefault("clarification_count", 0)


def reset_chat() -> None:
    """Clear displayed messages and the current clarification workflow."""
    st.session_state.messages = []
    st.session_state.pending_context = []
    st.session_state.clarification_count = 0


def render_message(message: dict, index: int) -> None:
    """Display one stored message and its optional query result."""
    with st.chat_message(message["role"]):
        st.write(message["content"])

        if "sql" in message:
            with st.expander("View generated SQL"):
                st.code(
                    message["sql"],
                    language="sql",
                    wrap_lines=True,
                )

        if "result" in message:
            result = message["result"]

            if result.empty:
                st.info(
                    "No matching records."
                    if ui_config.is_customer
                    else "No matching customers."
                )
            else:
                st.dataframe(
                    result,
                    hide_index=True,
                    width="stretch",
                )

                st.download_button(
                    label="Download this result as CSV",
                    data=message["csv"],
                    file_name=message["filename"],
                    mime="text/csv",
                    key=f"download_{index}",
                    on_click="ignore",
                )

        if "error" in message:
            with st.expander("Error details"):
                st.code(message["error"], language=None)


def process_question(question: str) -> dict:
    """Resolve a question using pending clarification context."""
    started = perf_counter()
    context = list(st.session_state.pending_context)

    if context:
        context.append(f"Customer answer: {question}")
    else:
        context.append(f"Original customer question: {question}")

    current_request = "\n\n".join(context)
    current_request += (
        "\n\nResolve the current request using all customer answers above. "
        "Generate SQL if the missing information has been supplied."
    )

    customer_messages = [
        entry.removeprefix("Original customer question: ").removeprefix(
            "Customer answer: "
        )
        for entry in context
        if entry.startswith(
            ("Original customer question: ", "Customer answer: ")
        )
    ]

    decision = generate_decision(
        current_request,
        customer_messages=customer_messages,
        dataset_schema=dataset_schema,
        provider=ui_config.provider,
        model=selected_model,
    )

    if isinstance(decision, UnsupportedDecision):
        st.session_state.pending_context = []
        st.session_state.clarification_count = 0

        return {
            "role": "assistant",
            "content": decision.message,
            "duration": perf_counter() - started,
        }

    if isinstance(decision, ClarificationDecision):
        if st.session_state.clarification_count >= MAX_CLARIFICATIONS:
            st.session_state.pending_context = []
            st.session_state.clarification_count = 0

            return {
                "role": "assistant",
                "content": (
                    "I could not resolve the request within three "
                    "clarification answers. Please start a new, "
                    "more specific question."
                ),
                "duration": perf_counter() - started,
            }

        context.append(
            f"Assistant clarification: {decision.question}"
        )

        st.session_state.pending_context = context
        st.session_state.clarification_count += 1

        return {
            "role": "assistant",
            "content": decision.question,
            "duration": perf_counter() - started,
        }

    if dataset_schema is None:
        result = query_dataframe(
            decision.sql,
            database=ui_config.database,
        )
    else:
        result = query_dataframe(
            decision.sql,
            database=ui_config.database,
            table_name=dataset_schema.table_name,
        )

    timestamp = datetime.now(UTC).strftime(
        "%Y%m%dT%H%M%S%fZ"
    )

    prefix = (
        "result" if ui_config.is_customer else "segment"
    )

    message = {
        "role": "assistant",
        "content": (
            f"Your query returned {len(result):,} "
            f"{'row' if len(result) == 1 else 'rows'}."
        ),
        "sql": decision.sql,
        "result": result,
        "csv": result.to_csv(index=False).encode("utf-8"),
        "filename": f"{prefix}_{timestamp}.csv",
        "duration": perf_counter() - started,
    }

    st.session_state.pending_context = []
    st.session_state.clarification_count = 0

    return message


with st.sidebar:
    if dataset_schema is None:
        st.title("Customer Segmentation")
        st.caption("Explore customer data in plain English.")
    else:
        st.title("Data Assistant")
        st.caption("Explore your business data in natural language.")

    st.divider()

    st.markdown("**Model provider**")
    st.write(provider_label)

    st.markdown("**Model**")
    st.code(selected_model, language=None)

    if ui_config.provider == "openai":
        st.caption(
            "Questions and dataset metadata are sent to OpenAI. "
            "Query execution and result tables remain local."
        )
    else:
        st.caption(
            "Model requests are sent to the configured Ollama server."
        )

    st.markdown("**Data access**")
    st.write(
        "Read-only dataset queries"
        if ui_config.is_customer
        else "Read-only customer queries"
    )

    if dataset_schema is not None:
        st.divider()

        st.markdown("**Dataset overview**")
        st.metric("Records", f"{dataset_schema.row_count:,}")
        st.metric("Columns", dataset_schema.column_count)

        with st.expander("Available columns"):
            for column in dataset_schema.columns:
                st.text(
                    f"{column.name} ({column.data_type})"
                )

                if column.description:
                    st.caption(column.description)

    st.button(
        "New conversation",
        on_click=reset_chat,
        width="stretch",
    )

    st.divider()

    st.markdown("**Example questions**")

    examples = (
        DEMO_EXAMPLES
        if dataset_schema is None
        else (
            dataset_schema.example_questions
            or DEFAULT_CUSTOMER_EXAMPLES
        )
    )

    for example in examples:
        st.write(example)

    st.divider()

    st.caption(
        "Clarification answers apply to the current request. "
        "After a result, the next question starts a new request."
    )


if dataset_schema is None:
    st.title("Customer Segmentation Assistant")
    st.caption(
        "Ask a question, clarify your criteria, and explore the results. "
        f"Powered by {provider_label}."
    )

    if os.getenv("SYNTHETIC_DEMO") == "1":
        st.info(
            "Synthetic demo: 300 fictional customers. Scores, actions and "
            "values are generated examples, not predictions from a trained model."
        )

else:
    st.title(dataset_schema.title)
    st.caption(dataset_schema.description)
    st.caption(
        "Ask questions about your dataset in natural language. "
        "Generated SQL and query results remain available for review."
    )


if not st.session_state.messages:
    with st.chat_message("assistant"):
        if dataset_schema is None:
            st.write(
                "What would you like to know about your customers? "
                "You can filter customer segments, compare groups, "
                "or find customers with the highest predicted churn risk."
            )
        else:
            st.write(
                "What would you like to know about your dataset? "
                "You can filter records, calculate metrics, "
                "rank results and compare groups."
            )


for index, message in enumerate(st.session_state.messages):
    render_message(message, index)


if st.session_state.pending_context:
    placeholder = "Answer the clarification question..."
elif ui_config.is_customer:
    placeholder = "Ask a question about your data..."
else:
    placeholder = "Ask a question about your customers..."


with st.container():
    question = st.chat_input(
        placeholder,
        max_chars=4000,
    )


if question and question.strip():
    question = question.strip()

    st.session_state.messages.append(
        {
            "role": "user",
            "content": question,
        }
    )

    try:
        with st.spinner(
            f"Preparing your answer with {provider_label}..."
        ):
            answer = process_question(question)

    except OllamaError as error:
        answer = {
            "role": "assistant",
            "content": format_ollama_error(error),
        }

    except OpenAIProviderError as error:
        answer = {
            "role": "assistant",
            "content": format_openai_error(error),
        }

    except (
        URLError,
        TimeoutError,
        OSError,
        ValueError,
        KeyError,
        duckdb.Error,
    ) as error:
        answer = {
            "role": "assistant",
            "content": (
                "The request could not be completed. "
                "Check the application configuration "
                "or rephrase your question."
            ),
        }

        if not ui_config.is_customer:
            answer["error"] = str(error)

    st.session_state.messages.append(answer)
    st.rerun()