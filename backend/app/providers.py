import httpx

OPENAI_STYLE = {
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "xai": "https://api.x.ai/v1",
}
NAMES = (*OPENAI_STYLE, "anthropic")

class ProviderError(Exception):
    pass

def complete(provider, key, model, system, message, temperature, history=()):
    """Return (text, input_tokens, output_tokens)."""
    turns = [*history, {"role": "user", "content": message}]
    if provider == "anthropic":
        url = "https://api.anthropic.com/v1/messages"
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        body = {"model": model, "max_tokens": 2048, "system": system, "messages": turns}
    else:
        url = f"{OPENAI_STYLE[provider]}/chat/completions"
        headers = {"Authorization": f"Bearer {key}"}
        body = {"model": model, "messages": [{"role": "system", "content": system}, *turns]}
        if provider != "openai":  # some OpenAI models reject a custom temperature
            body["temperature"] = temperature
    try:
        r = httpx.post(url, headers=headers, json=body, timeout=60)
        if r.status_code != 200:
            # the provider's body is not passed on: it can echo parts of the key
            raise ProviderError(f"{provider} returned HTTP {r.status_code}")
        d = r.json()
        if provider == "anthropic":
            text = "".join(b.get("text", "") for b in d["content"])
            return text, d["usage"]["input_tokens"], d["usage"]["output_tokens"]
        u = d.get("usage") or {}
        return d["choices"][0]["message"]["content"] or "", u.get("prompt_tokens", 0), u.get("completion_tokens", 0)
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
        raise ProviderError(f"{provider} request failed ({type(e).__name__})")
