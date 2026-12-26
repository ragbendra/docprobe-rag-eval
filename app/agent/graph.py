"""LangGraph loop: model -> tools -> model, ending in an evidence check.
The tool limit and the citation check are enforced in code, not left to the prompt."""
from __future__ import annotations

import json
import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.agent.jsonio import extract_json
from app.agent.prompts import PROMPTS
from app.agent.tools import SPECS, Toolbox, ToolError
from app.llm.client import LLMClient, LLMResponse

NOT_FOUND = "Not found in documents."
LIMIT_MESSAGE = "Stopped: this request reached the limit of {n} tool calls without an answer."


class State(TypedDict):
    messages: list[dict]
    calls: int
    steps: list[dict]
    pending: LLMResponse | None
    input_tokens: int
    output_tokens: int
    stopped: bool


def check_citations(cited: list, retrieved: dict[str, dict]) -> tuple[list[dict], list[str]]:
    """Keep only citations to chunks that were actually retrieved."""
    good, bad, seen = [], [], set()
    for item in cited:
        chunk_id = str(item)
        if chunk_id in retrieved:
            if chunk_id not in seen:
                good.append(retrieved[chunk_id])
                seen.add(chunk_id)
        else:
            bad.append(chunk_id)
    return good, bad


def run_agent(llm: LLMClient, toolbox: Toolbox, question: str, prompt_version: str, max_calls: int = 4) -> dict:
    def model_node(state: State) -> dict:
        r = llm.chat(state["messages"], SPECS)
        msg: dict = {"role": "assistant", "content": r.content}
        if r.tool_calls:
            msg["tool_calls"] = [{"id": c.id, "type": "function",
                                  "function": {"name": c.name, "arguments": c.arguments}} for c in r.tool_calls]
        return {"messages": state["messages"] + [msg], "pending": r,
                "input_tokens": state["input_tokens"] + r.input_tokens,
                "output_tokens": state["output_tokens"] + r.output_tokens}

    def tool_node(state: State) -> dict:
        messages, steps, calls, stopped = list(state["messages"]), list(state["steps"]), state["calls"], False
        for call in state["pending"].tool_calls:
            if calls >= max_calls:
                stopped = True
                break
            calls += 1
            started, error = time.perf_counter(), None
            try:
                args = json.loads(call.arguments or "{}")
                if not isinstance(args, dict):
                    raise ValueError
            except ValueError:
                args, error = {"raw": call.arguments}, "Arguments were not a JSON object."
            if error is None:
                try:
                    output = toolbox.run(call.name, args)
                except ToolError as exc:
                    error = str(exc)
                except Exception as exc:  # a broken tool must not take the request down
                    error = f"Tool failed: {type(exc).__name__}"
            if error is not None:
                output = f"ERROR: {error}"
            steps.append({"tool": call.name, "args": args, "ok": error is None, "error": error,
                          "duration_ms": int((time.perf_counter() - started) * 1000)})
            messages.append({"role": "tool", "tool_call_id": call.id, "content": output})
        return {"messages": messages, "steps": steps, "calls": calls, "stopped": stopped}

    graph = StateGraph(State)
    graph.add_node("model", model_node)
    graph.add_node("tools", tool_node)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", lambda s: "tools" if s["pending"].tool_calls else END)
    # after the last allowed call the model gets one turn to answer; asking for more tools stops the run
    graph.add_conditional_edges("tools", lambda s: END if s["stopped"] else "model")
    final = graph.compile().invoke(
        {"messages": [{"role": "system", "content": PROMPTS[prompt_version]},
                      {"role": "user", "content": question}],
         "calls": 0, "steps": [], "pending": None, "input_tokens": 0, "output_tokens": 0, "stopped": False},
        {"recursion_limit": 2 * max_calls + 6})

    out = {"steps": final["steps"], "retrieved": list(toolbox.retrieved.values()),
           "input_tokens": final["input_tokens"] + toolbox.extra_tokens[0],
           "output_tokens": final["output_tokens"] + toolbox.extra_tokens[1],
           "citations": [], "rejected_citations": [], "stopped": final["stopped"]}
    if final["stopped"]:
        return out | {"found": False, "answer": LIMIT_MESSAGE.format(n=max_calls)}

    content = final["pending"].content
    data = extract_json(content)
    if data is None:
        return out | {"found": False, "answer": NOT_FOUND, "format_error": content[:500]}
    cited = data.get("citations") if isinstance(data.get("citations"), list) else []
    citations, rejected = check_citations(cited, toolbox.retrieved)
    found = data.get("found") is True
    answer = str(data.get("answer") or "").strip() or NOT_FOUND
    # an answer built from search results must keep at least one valid citation
    used_only_other_tools = not toolbox.retrieved and any(
        s["ok"] and s["tool"] != "search_documents" for s in final["steps"])
    if found and not citations and not used_only_other_tools:
        found, answer = False, NOT_FOUND
    return out | {"found": found, "answer": answer, "citations": citations, "rejected_citations": rejected}
