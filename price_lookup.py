"""Minimal tool-use demo: Claude can call one function to look up a product price.

Usage:
    export ANTHROPIC_API_KEY="your-key"
    python price_lookup.py "How much is the wireless mouse?"
"""

import json
import sys
from pathlib import Path

import anthropic

MODEL = "claude-sonnet-5-5"  # change to any current Claude model
PRODUCTS_FILE = Path(__file__).parent / "products.json"
MAX_TURNS = 5  # safety limit so a confused model can't loop forever


# --------------------------------------------------------------------------
# 1. The function the model is allowed to call (runs on YOUR machine)
# --------------------------------------------------------------------------
def get_product_price(product_name: str) -> dict:
    """Look up a product's price in the local products.json file."""
    products = json.loads(PRODUCTS_FILE.read_text())
    for name, info in products.items():
        if name.lower() == product_name.strip().lower():
            return {"product": name, "price": info["price"], "currency": info["currency"]}
    return {"error": f"No product named '{product_name}'.", "available_products": list(products)}


# Maps tool names (what the model asks for) to real Python functions.
TOOL_FUNCTIONS = {"get_product_price": get_product_price}


# --------------------------------------------------------------------------
# 2. The tool description the model sees (a JSON Schema, not your code)
# --------------------------------------------------------------------------
TOOLS = [
    {
        "name": "get_product_price",
        "description": "Look up the current price of a product in the local catalog.",
        "input_schema": {
            "type": "object",
            "properties": {
                "product_name": {
                    "type": "string",
                    "description": "The product's name, e.g. 'Wireless Mouse'",
                }
            },
            "required": ["product_name"],
        },
    }
]


# --------------------------------------------------------------------------
# 3. The tool-use loop
# --------------------------------------------------------------------------
def ask(question: str) -> str:
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
    messages = [{"role": "user", "content": question}]

    for _ in range(MAX_TURNS):
        # Step A: send the conversation + tool definitions to the model.
        response = client.messages.create(
            model=MODEL, max_tokens=1024, tools=TOOLS, messages=messages
        )

        # Step B: save the model's reply (including any tool_use blocks) to history.
        messages.append({"role": "assistant", "content": response.content})

        # Step C: if the model didn't ask for a tool, it's done -> return its answer.
        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")

        # Step D: run every tool the model requested and collect the results.
        tool_results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            print(f"[tool call] {block.name}({block.input})")
            func = TOOL_FUNCTIONS.get(block.name)
            if func is None:
                result, is_error = {"error": f"Unknown tool '{block.name}'"}, True
            else:
                result, is_error = func(**block.input), False
            print(f"[tool result] {result}")
            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,  # must match the request's id
                    "content": json.dumps(result),
                    "is_error": is_error,
                }
            )

        # Step E: send the results back as a "user" message, then loop to Step A.
        messages.append({"role": "user", "content": tool_results})

    return "Stopped: too many tool-use turns."


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How much does the mechanical keyboard cost?"
    print(ask(question))
