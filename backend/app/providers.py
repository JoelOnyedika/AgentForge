import json, os, time
import httpx
from . import tools as registry

OPENAI_STYLE = {
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "xai": "https://api.x.ai/v1",
}
if os.getenv("LOCAL_MODEL_URL"):  # e.g. Ollama: http://localhost:11434/v1
    OPENAI_STYLE["local"] = os.environ["LOCAL_MODEL_URL"].rstrip("/")
NAMES = (*OPENAI_STYLE, "anthropic", "mock")
KEYLESS = ("mock", "local")
MAX_STEPS = 5

class ProviderError(Exception):
    pass

def _post(provider, url, headers, body):
    r = httpx.post(url, headers=headers, json=body, timeout=60)
    if r.status_code in (429, 502, 503):  # temporary: try once more
        time.sleep(1)
        r = httpx.post(url, headers=headers, json=body, timeout=60)
    if r.status_code != 200:
        # the provider's body is not passed on: it can echo parts of the key
        raise ProviderError(f"{provider} returned HTTP {r.status_code}")
    return r.json()

def complete(provider, key, model, system, message, temperature, history=(), tools=()):
    """Run the model and its tool calls. Returns (text, input_tokens, output_tokens, calls)."""
    if provider == "mock":  # no network, no key: for trying the app and for tests
        return f"Mock reply to: {message}", 0, 0, []
    turns = [*history, {"role": "user", "content": message}]
    claude = provider == "anthropic"
    tokens_in = tokens_out = 0
    calls = []
    box = tools if isinstance(tools, dict) else registry.box(tools)

    def use(name, args):
        start = time.monotonic()
        result = box[name][1](args) if name in box else "Error: tool not allowed"
        calls.append({"tool": name, "arguments": args, "result": result, "ok": not result.startswith("Error"),
                      "ms": int((time.monotonic() - start) * 1000)})
        return result

    if claude:
        url = "https://api.anthropic.com/v1/messages"
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        body = {"model": model, "max_tokens": 2048, "system": system, "messages": turns}
        if box:
            body["tools"] = [{"name": s["name"], "description": s["description"], "input_schema": s["parameters"]}
                             for s, _ in box.values()]
    else:
        url = f"{OPENAI_STYLE[provider]}/chat/completions"
        headers = {"Authorization": f"Bearer {key or 'local'}"}
        turns.insert(0, {"role": "system", "content": system})
        body = {"model": model, "messages": turns}
        if provider != "openai":  # some OpenAI models reject a custom temperature
            body["temperature"] = temperature
        if box:
            body["tools"] = [{"type": "function", "function": s} for s, _ in box.values()]
    try:
        for _ in range(MAX_STEPS):
            d = _post(provider, url, headers, body)
            u = d.get("usage") or {}
            tokens_in += u.get("input_tokens" if claude else "prompt_tokens", 0)
            tokens_out += u.get("output_tokens" if claude else "completion_tokens", 0)
            if claude:
                wanted = [b for b in d["content"] if b["type"] == "tool_use"]
                if not wanted:
                    text = "".join(b.get("text", "") for b in d["content"])
                    return text, tokens_in, tokens_out, calls
                turns.append({"role": "assistant", "content": d["content"]})
                turns.append({"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": b["id"], "content": use(b["name"], b["input"])} for b in wanted]})
            else:
                reply = d["choices"][0]["message"]
                if not reply.get("tool_calls"):
                    return reply.get("content") or "", tokens_in, tokens_out, calls
                turns.append(reply)
                for t in reply["tool_calls"]:
                    try:
                        args = json.loads(t["function"]["arguments"] or "{}")
                    except ValueError:
                        args = None
                    turns.append({"role": "tool", "tool_call_id": t["id"], "content": use(t["function"]["name"], args)})
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as e:
        raise ProviderError(f"{provider} request failed ({type(e).__name__})")
    raise ProviderError("Too many tool steps")

def stream(provider, key, model, system, message, temperature, history=()):
    """Yield (text_delta, input_tokens, output_tokens). No tools."""
    if provider == "mock":
        yield f"Mock reply to: {message}", 0, 0
        return
    turns = [*history, {"role": "user", "content": message}]
    claude = provider == "anthropic"
    if claude:
        url = "https://api.anthropic.com/v1/messages"
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        body = {"model": model, "max_tokens": 2048, "system": system, "messages": turns, "stream": True}
    else:
        url = f"{OPENAI_STYLE[provider]}/chat/completions"
        headers = {"Authorization": f"Bearer {key or 'local'}"}
        body = {"model": model, "messages": [{"role": "system", "content": system}, *turns], "stream": True}
        if provider != "openai":
            body["temperature"] = temperature
        else:
            body["stream_options"] = {"include_usage": True}
    try:
        with httpx.stream("POST", url, headers=headers, json=body, timeout=60) as r:
            if r.status_code != 200:
                raise ProviderError(f"{provider} returned HTTP {r.status_code}")
            for line in r.iter_lines():
                if not line.startswith("data:") or line.endswith("[DONE]"):
                    continue
                d = json.loads(line[5:])
                if claude:
                    u = d.get("usage") or d.get("message", {}).get("usage") or {}
                    yield d.get("delta", {}).get("text", ""), u.get("input_tokens", 0), u.get("output_tokens", 0)
                else:
                    u = d.get("usage") or d.get("x_groq", {}).get("usage") or {}
                    delta = (d.get("choices") or [{}])[0].get("delta", {}).get("content") or ""
                    yield delta, u.get("prompt_tokens", 0), u.get("completion_tokens", 0)
    except (httpx.HTTPError, ValueError, KeyError, AttributeError) as e:
        raise ProviderError(f"{provider} request failed ({type(e).__name__})")
