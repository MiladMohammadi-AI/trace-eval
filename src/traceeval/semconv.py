"""OpenTelemetry attribute names used by TraceEval.

The ``gen_ai.*`` names follow the OpenTelemetry GenAI semantic conventions v0.1.0
(repository ``open-telemetry/semantic-conventions-genai``). Those conventions have
"Development" status, so they are pinned here instead of being imported.
Names under ``traceeval.*`` are defined by this project.
"""

GENAI_SEMCONV_VERSION = "0.1.0"

OPERATION = "gen_ai.operation.name"
AGENT_NAME = "gen_ai.agent.name"
CONVERSATION_ID = "gen_ai.conversation.id"
PROVIDER = "gen_ai.provider.name"
REQUEST_MODEL = "gen_ai.request.model"
RESPONSE_MODEL = "gen_ai.response.model"
REQUEST_TEMPERATURE = "gen_ai.request.temperature"
REQUEST_SEED = "gen_ai.request.seed"
FINISH_REASONS = "gen_ai.response.finish_reasons"
TIME_TO_FIRST_CHUNK = "gen_ai.response.time_to_first_chunk"
INPUT_TOKENS = "gen_ai.usage.input_tokens"
OUTPUT_TOKENS = "gen_ai.usage.output_tokens"
INPUT_MESSAGES = "gen_ai.input.messages"
OUTPUT_MESSAGES = "gen_ai.output.messages"
PROMPT_NAME = "gen_ai.prompt.name"
PROMPT_VERSION = "gen_ai.prompt.version"
TOOL_NAME = "gen_ai.tool.name"
TOOL_TYPE = "gen_ai.tool.type"
TOOL_CALL_ID = "gen_ai.tool.call.id"
TOOL_ARGUMENTS = "gen_ai.tool.call.arguments"
TOOL_RESULT = "gen_ai.tool.call.result"
RETRIEVAL_TOP_K = "gen_ai.retrieval.top_k"
RETRIEVAL_QUERY = "gen_ai.retrieval.query.text"
RETRIEVAL_DOCUMENTS = "gen_ai.retrieval.documents"
ERROR_TYPE = "error.type"

EVALUATION_EVENT = "gen_ai.evaluation.result"
EVALUATION_NAME = "gen_ai.evaluation.name"
EVALUATION_SCORE = "gen_ai.evaluation.score.value"
EVALUATION_LABEL = "gen_ai.evaluation.score.label"
EVALUATION_EXPLANATION = "gen_ai.evaluation.explanation"

KIND = "traceeval.span.kind"
AGENT_VERSION = "traceeval.agent.version"
CONFIG_HASH = "traceeval.config.hash"
RUN_ID = "traceeval.run.id"
CASE_ID = "traceeval.case.id"
CORRELATION_ID = "traceeval.correlation.id"
FIXTURE = "traceeval.model.is_fixture"
TOOL_ATTEMPT = "traceeval.tool.attempt"
SELECTED_TOOLS = "traceeval.tool_selection.names"
DOCUMENT_IDS = "traceeval.retrieval.document_ids"

# Attributes that carry prompts, responses, tool payloads or retrieved text.
CONTENT_ATTRIBUTES = frozenset(
    {
        INPUT_MESSAGES,
        OUTPUT_MESSAGES,
        TOOL_ARGUMENTS,
        TOOL_RESULT,
        RETRIEVAL_QUERY,
        RETRIEVAL_DOCUMENTS,
        "gen_ai.system_instructions",
        "gen_ai.tool.definitions",
        "gen_ai.prompt.variables",
        # Names emitted by older GenAI instrumentations.
        "gen_ai.prompt",
        "gen_ai.completion",
        "input.value",
        "output.value",
    }
)
# Reasoning text is never stored, whatever the capture setting.
FORBIDDEN_MARKERS = ("reasoning_content", "reasoning.content", "chain_of_thought", "thinking")
