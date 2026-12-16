"""GenAI semantic conventions (status: Development) for agent, tool and LLM spans.

Attribute names are written out as strings on purpose: in opentelemetry-semantic-conventions 0.67b1
the Python gen_ai constants are flagged 'moved to the semantic-conventions-genai repository'.
The names below follow that spec: invoke_agent / execute_tool / chat spans and gen_ai.usage.* tokens.
"""
import json, os, time
from openai import OpenAI
from opentelemetry import trace
from opentelemetry.trace import SpanKind, Status, StatusCode

LLM_URL = os.getenv("LLM_URL", "http://127.0.0.1:8954/v1")
MODEL = os.getenv("LLM_MODEL", "qwen3-4b")
CAPTURE = os.getenv("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "false").lower() == "true"
client = OpenAI(base_url=LLM_URL, api_key="local")
tracer = trace.get_tracer("thistlegate.genai")


def agent_span(name, description, conversation_id=None):
    """invoke_agent <name>: one span per agent run."""
    attrs = {"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": name, "gen_ai.agent.description": description,
             "gen_ai.provider.name": "llama.cpp"}
    if conversation_id:
        attrs["gen_ai.conversation.id"] = conversation_id
    return tracer.start_as_current_span(f"invoke_agent {name}", kind=SpanKind.INTERNAL, attributes=attrs)


def tool_span(name, call_id=None, arguments=None):
    """execute_tool <name>: one span per tool call."""
    attrs = {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": name, "gen_ai.tool.type": "function"}
    if call_id:
        attrs["gen_ai.tool.call.id"] = call_id
    if CAPTURE and arguments is not None:
        attrs["gen_ai.tool.call.arguments"] = json.dumps(arguments)
    return tracer.start_as_current_span(f"execute_tool {name}", kind=SpanKind.INTERNAL, attributes=attrs)


def chat(messages, max_tokens=300, temperature=0.0, json_mode=True):
    """chat <model>: one span per LLM call, with token usage."""
    with tracer.start_as_current_span(f"chat {MODEL}", kind=SpanKind.CLIENT, attributes={
            "gen_ai.operation.name": "chat", "gen_ai.provider.name": "llama.cpp", "gen_ai.request.model": MODEL,
            "gen_ai.request.max_tokens": max_tokens, "gen_ai.request.temperature": temperature,
            "server.address": "127.0.0.1", "server.port": int(LLM_URL.split(":")[2].split("/")[0])}) as span:
        if CAPTURE:
            span.set_attribute("gen_ai.input.messages", json.dumps(messages))
        kw = {"response_format": {"type": "json_object"}} if json_mode else {}
        try:
            r = client.chat.completions.create(model=MODEL, messages=messages, max_tokens=max_tokens, temperature=temperature, **kw)
        except Exception as e:  # noqa: BLE001
            span.record_exception(e); span.set_status(Status(StatusCode.ERROR, type(e).__name__)); raise
        u = r.usage
        span.set_attribute("gen_ai.response.model", r.model)
        span.set_attribute("gen_ai.response.id", r.id)
        span.set_attribute("gen_ai.response.finish_reasons", [c.finish_reason for c in r.choices])
        span.set_attribute("gen_ai.usage.input_tokens", u.prompt_tokens)
        span.set_attribute("gen_ai.usage.output_tokens", u.completion_tokens)
        cached = getattr(getattr(u, "prompt_tokens_details", None), "cached_tokens", None)
        if cached is not None:
            span.set_attribute("gen_ai.usage.cache_read.input_tokens", cached)
        text = r.choices[0].message.content or ""
        if CAPTURE:
            span.set_attribute("gen_ai.output.messages", json.dumps([{"role": "assistant", "content": text}]))
        return text


def chat_json(messages, max_tokens=300):
    text = chat(messages, max_tokens=max_tokens)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        s, e = text.find("{"), text.rfind("}")
        return json.loads(text[s:e + 1]) if s >= 0 and e > s else {}
