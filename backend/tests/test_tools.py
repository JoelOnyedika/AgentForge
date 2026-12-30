import copy
import httpx
from app import providers, tools

def test_calculator_is_safe():
    assert tools.call("calculator", {"expression": "2*(3+4)"}, ["calculator"]) == "14.0"
    for bad in ("__import__('os')", "9**9**9", "1/0", "a+1"):
        assert tools.call("calculator", {"expression": bad}, ["calculator"]).startswith("Error")
    assert tools.call("calculator", {"expression": "1"}, []) == "Error: tool not allowed"

def run(monkeypatch, provider, replies):
    sent = []
    def fake(url, headers, json, timeout):
        sent.append(copy.deepcopy(json))
        return httpx.Response(200, json=replies[len(sent) - 1])
    monkeypatch.setattr(httpx, "post", fake)
    text, _, _, calls = providers.complete(provider, "k", "m", "s", "hi", 0, tools=["calculator"])
    assert text == "done" and calls[0]["result"] == "4.0"
    return sent[1]["messages"][-1]

def test_openai_style_tool_loop(monkeypatch):
    ask = {"role": "assistant", "content": None, "tool_calls": [
        {"id": "1", "type": "function", "function": {"name": "calculator", "arguments": '{"expression": "2+2"}'}}]}
    last = run(monkeypatch, "groq", [{"choices": [{"message": ask}]}, {"choices": [{"message": {"content": "done"}}]}])
    assert last == {"role": "tool", "tool_call_id": "1", "content": "4.0"}

def test_claude_tool_loop(monkeypatch):
    ask = {"content": [{"type": "tool_use", "id": "1", "name": "calculator", "input": {"expression": "2+2"}}]}
    last = run(monkeypatch, "anthropic", [ask, {"content": [{"type": "text", "text": "done"}]}])
    assert last["content"][0] == {"type": "tool_result", "tool_use_id": "1", "content": "4.0"}
