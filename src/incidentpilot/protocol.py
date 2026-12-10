"""Wire adapters for native function calls and schema-constrained local models."""

import json


def payload(model, messages, tools, protocol):
    result = {"model": model, "temperature": 0, "max_tokens": 400}
    if protocol == "functions":
        return {
            **result,
            "messages": messages,
            "tools": tools,
            "parallel_tool_calls": False,
            "tool_choice": "required"
            if len(tools) > 1
            else {"type": "function", "function": {"name": tools[0]["function"]["name"]}},
        }
    # Local models often have JSON grammar support but no reliable function-call template.
    options = []
    for item in tools:
        fn = item["function"]
        options.append(
            {
                "type": "object",
                "description": fn["description"],
                "properties": {
                    "name": {"type": "string", "enum": [fn["name"]]},
                    "arguments": fn["parameters"],
                },
                "required": ["name", "arguments"],
                "additionalProperties": False,
            }
        )
    schema = {
        "type": "object",
        "properties": {"call": {"anyOf": options}},
        "required": ["call"],
        "additionalProperties": False,
    }
    history = []
    for message in messages:
        if message["role"] == "tool":
            history.append({"role": "user", "content": "Tool output: " + message["content"]})
        elif message["role"] == "assistant":
            fn = message["tool_calls"][0]["function"]
            history.append(
                {
                    "role": "assistant",
                    "content": json.dumps(
                        {"call": {"name": fn["name"], "arguments": json.loads(fn["arguments"])}}
                    ),
                }
            )
        else:
            history.append(dict(message))
    history[0]["content"] += " Return one JSON call with name and arguments. Available functions: "
    history[0]["content"] += ", ".join(t["function"]["name"] for t in tools)
    return {
        **result,
        "messages": history,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "diagnostic_action", "strict": True, "schema": schema},
        },
    }


def calls(message, protocol, turn):
    if protocol == "functions":
        return message.get("tool_calls", [])
    call = json.loads(message["content"])["call"]
    return [
        {
            "id": f"step-{turn}",
            "type": "function",
            "function": {"name": call["name"], "arguments": json.dumps(call["arguments"])},
        }
    ]
