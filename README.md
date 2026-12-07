# Tool-Use Demo: Product Price Lookup

A minimal example of giving Claude one function it can call. Ask a question like
*"How much is the wireless mouse?"* and Claude looks the answer up in a local
file (`products.json`) instead of guessing.

## Setup

```bash
pip install anthropic
export ANTHROPIC_API_KEY="your-key"
python price_lookup.py "How much is the wireless mouse?"
```

Files:

- `price_lookup.py` — the function, the tool definition, and the loop
- `products.json` — the local "database"

## The key idea

**The model never runs your code.** It can only *ask* for a function to be run.
Your script does the running and reports back. Tool use is a conversation with
a few extra message types.

## The tool-use loop, step by step

```
 you ──question + tool list──▶ model
 you ◀──"call get_product_price"── model      (stop_reason = "tool_use")
 you run the function locally
 you ──tool_result──▶ model
 you ◀──final answer── model                   (stop_reason = "end_turn")
```

### Step 0: Define the tool (before the loop)

`TOOLS` describes the function to the model: a `name`, a plain-English
`description`, and an `input_schema` (JSON Schema) listing the arguments. The
model uses the description to decide *when* to call the tool and the schema to
decide *how*. Write the description as if explaining it to a new coworker.

### Step A: Send the question and the tool list

```python
client.messages.create(model=MODEL, max_tokens=1024, tools=TOOLS, messages=messages)
```

The model reads the question and sees that a tool is available. If the
question can be answered without it (like "hello"), the model just replies. If
it needs the price, it requests the tool.

### Step B: Save the model's reply to the history

```python
messages.append({"role": "assistant", "content": response.content})
```

The API is stateless, so you resend the whole conversation every time. The
reply, including its `tool_use` block, must be kept so the next request makes
sense. A `tool_use` block looks like this:

```json
{ "type": "tool_use", "id": "toolu_abc123", "name": "get_product_price",
  "input": { "product_name": "Wireless Mouse" } }
```

### Step C: Check `stop_reason`

- `"tool_use"` → the model is waiting on you. Continue to Step D.
- anything else (usually `"end_turn"`) → the model is finished. Print its text and stop.

This one check is what turns a single request into a loop.

### Step D: Run the function yourself

For each `tool_use` block, look up `block.name` in `TOOL_FUNCTIONS`, call it
with `**block.input`, and capture the result. This is where your real code
runs: reading a file, hitting a database, calling an API. If the model asks
for an unknown tool or your function fails, return an error result with
`is_error: True` so the model can recover rather than crash your script.

### Step E: Send the result back

```python
{"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(result)}
```

Results go back in a `user` message. The `tool_use_id` must match the `id` of
the request it answers, which is how the model pairs answers to calls (it may
request several tools at once). Then the loop returns to Step A, and the model
now sees the price and writes a natural-language answer.

## Example run

```
$ python price_lookup.py "How much is the wireless mouse?"
[tool call] get_product_price({'product_name': 'Wireless Mouse'})
[tool result] {'product': 'Wireless Mouse', 'price': 24.5, 'currency': 'USD'}
The Wireless Mouse costs $24.50 USD.
```

## Things to try

- Ask about a product that doesn't exist. The function returns an error plus
  the list of valid names, and the model usually recovers on its own.
- Ask about two products in one question. The model may request both tools in
  a single turn (Step D handles multiple blocks).
- Add a second function (e.g. `list_products`): add one entry to `TOOLS` and
  one to `TOOL_FUNCTIONS`. The loop itself doesn't change.

## Notes

- `MAX_TURNS` caps the loop so a misbehaving model can't run forever.
- Never pass model-supplied arguments straight into something dangerous (shell
  commands, SQL, file paths) without validating them first.
