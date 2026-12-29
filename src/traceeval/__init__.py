"""TraceEval: observability and continuous evaluation for AI agents."""

from traceeval.instrumentation import (
    agent_span,
    extract_context,
    flush,
    init,
    inject_context,
    model_span,
    record_evaluation,
    record_usage,
    retrieval_span,
    shutdown,
    span,
    tool,
    tool_span,
)
from traceeval.privacy import PrivacyPolicy

__version__ = "1.0.0rc1"
__all__ = [
    "PrivacyPolicy",
    "__version__",
    "agent_span",
    "extract_context",
    "flush",
    "init",
    "inject_context",
    "model_span",
    "record_evaluation",
    "record_usage",
    "retrieval_span",
    "shutdown",
    "span",
    "tool",
    "tool_span",
]
