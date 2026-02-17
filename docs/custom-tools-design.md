# Custom Tools Design: Web Demo Implementation

This document describes how the `examples/web_demo/` implements custom MCP tools using the Claude Agent SDK, so the pattern can be reused in other applications.

## Architecture Overview

```
┌──────────────────────┐       WebSocket        ┌──────────────────────┐
│   Frontend (React)   │◄──────────────────────►│   Backend (Python)   │
│                      │                         │                      │
│  - Renders tool UIs  │  tool_use / tool_result │  - Defines tools     │
│  - Handles user I/O  │  ask_user_question      │  - Runs SDK client   │
│  - Dispatches state  │  show_form / responses   │  - Bridges futures   │
└──────────────────────┘                         └────────┬─────────────┘
                                                          │
                                                          │ In-process MCP
                                                          ▼
                                                 ┌──────────────────────┐
                                                 │  Claude Code CLI     │
                                                 │  (subprocess)        │
                                                 └──────────────────────┘
```

The SDK's in-process MCP server runs inside the Python backend. Claude calls tools via the CLI subprocess, the CLI routes to the in-process server, the server invokes the Python handler, and results flow back. For interactive tools (user questions, forms), the handler suspends on an `asyncio.Future` until the frontend responds over WebSocket.

## Tool Categories

The demo implements two categories of tools:

| Category | Tools | Behavior |
|---|---|---|
| **Fire-and-forget** | `ShowTable`, `ShowChart` | Handler returns immediately. Frontend renders the data from `tool_use.input`. |
| **Interactive (blocking)** | `AskUserQuestion`, `ShowForm` | Handler creates a `Future`, sends a WS message to the frontend, and `await`s the user's response. |

## Backend: Defining Tools

### 1. The `@tool` Decorator

Every tool is defined with `@tool(name, description, input_schema)` from `claude_agent_sdk`:

```python
from claude_agent_sdk import tool

@tool(
    "ShowTable",
    "Display tabular data in the chat.",
    {
        "type": "object",
        "properties": {
            "headers": {"type": "array", "items": {"type": "string"}},
            "rows":    {"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
        },
        "required": ["headers", "rows"],
    },
)
async def show_table(args: dict[str, Any]) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": f"Table displayed with {len(args['rows'])} rows."}],
        "is_error": False,
    }
```

**Return format**: `{"content": [{"type": "text", "text": "..."}], "is_error": bool}`. The `content` list can also contain `{"type": "image", "data": ..., "mimeType": ...}`.

**Schema format**: Either a full JSON Schema dict (with `type`/`properties`/`required`), a simple `{name: type}` mapping (auto-converted), or a `TypedDict` class.

### 2. Interactive Tools with Future-Based Bridging

Interactive tools pause execution until the user responds. The pattern:

```python
# Per-connection mutable state (defined in the WS handler closure)
pending_questions: dict[str, asyncio.Future[str]] = {}
question_counter = 0

@tool("AskUserQuestion", "Ask the user a question.", {...schema...})
async def ask_user_question(args: dict[str, Any]) -> dict[str, Any]:
    nonlocal question_counter
    qid = str(question_counter)
    question_counter += 1

    # 1. Create a future
    future: asyncio.Future[str] = asyncio.get_event_loop().create_future()
    pending_questions[qid] = future

    # 2. Push question to frontend via WebSocket
    await ws.send_json({
        "type": "ask_user_question",
        "question_id": qid,
        "questions": args.get("questions", []),
    })

    # 3. Block until frontend resolves the future (or timeout)
    try:
        answer = await asyncio.wait_for(future, timeout=300)
    except asyncio.TimeoutError:
        return {"content": [{"type": "text", "text": "User did not respond in time."}], "is_error": True}
    finally:
        pending_questions.pop(qid, None)

    return {"content": [{"type": "text", "text": answer}], "is_error": False}
```

The WS message handler resolves the future when the user responds:

```python
elif msg_type == "ask_user_response":
    qid = data.get("question_id", "")
    answer = data.get("answer", "")
    if qid in pending_questions:
        pending_questions[qid].set_result(answer)
```

**Key insight**: Tools are defined as closures inside the WebSocket handler so they can capture per-connection state (`ws`, `pending_questions`, counters). Each connection gets its own tool instances.

### 3. Registering Tools with the SDK

```python
from claude_agent_sdk import create_sdk_mcp_server, ClaudeAgentOptions, ClaudeSDKClient

# Bundle tools into an in-process MCP server
server = create_sdk_mcp_server(
    name="web_demo",
    version="1.0.0",
    tools=[ask_user_question, show_table, show_chart, show_form],
)

# Configure the SDK client
options = ClaudeAgentOptions(
    mcp_servers={"web_demo": server},
    # Disable the built-in AskUserQuestion so our custom one is used instead
    disallowed_tools=["AskUserQuestion"],
    # Allowlist our custom tools (MCP tools are prefixed: mcp__{server_name}__{tool_name})
    allowed_tools=[
        "mcp__web_demo__AskUserQuestion",
        "mcp__web_demo__ShowTable",
        "mcp__web_demo__ShowChart",
        "mcp__web_demo__ShowForm",
    ],
    include_partial_messages=True,
    permission_mode="bypassPermissions",
)

client = ClaudeSDKClient(options=options)
await client.connect()
```

**Tool naming convention**: When registered via an MCP server named `"web_demo"`, tool `"ShowTable"` becomes `mcp__web_demo__ShowTable` in the allowed_tools list.

## Backend: Message Forwarding

A background task reads SDK messages and forwards them to the frontend:

```python
async for message in client.receive_messages():
    if isinstance(message, AssistantMessage):
        for block in message.content:
            if isinstance(block, ToolUseBlock):
                await ws.send_json({"type": "tool_use", "id": block.id, "name": block.name, "input": block.input})
            elif isinstance(block, TextBlock):
                await ws.send_json({"type": "assistant_text", "text": block.text})

    elif isinstance(message, UserMessage):
        for block in message.content:
            if isinstance(block, ToolResultBlock):
                await ws.send_json({"type": "tool_result", "tool_use_id": block.tool_use_id, ...})

    elif isinstance(message, StreamEvent):
        # Forward streaming deltas for real-time typing
        ...

    elif isinstance(message, ResultMessage):
        await ws.send_json({"type": "result", "cost": message.total_cost_usd, ...})
```

## Frontend: Rendering Tool Calls

### Dispatch Pattern

The frontend uses a React `useReducer` with these relevant actions:

| Action | Trigger | Effect |
|---|---|---|
| `TOOL_USE` | WS `tool_use` message | Appends `{id, name, input}` to current assistant message's `toolCalls` |
| `TOOL_RESULT` | WS `tool_result` message | Finds matching tool call by `toolUseId`, sets `result` and `isError` |
| `ASK_USER_QUESTION` | WS `ask_user_question` | Sets `pendingQuestion` state with `questionId` + matched `toolUseId` |
| `ASK_USER_ANSWERED` | User submits answer | Clears pending, stores answer in `submittedData[toolUseId]` |
| `SHOW_FORM` / `FORM_SUBMITTED` | Same pattern as questions | Same future-resolution pattern for forms |

### Component Routing (`ToolCall.tsx`)

The `ToolCallBlock` component strips the MCP prefix and routes to specialized renderers:

```tsx
const displayName = name.replace(/^mcp__\w+__/, "");

if (displayName === "ShowTable")        return <ShowTableView {...input} />;
if (displayName === "ShowChart")        return <ShowChartView {...input} />;
if (displayName === "AskUserQuestion")  return <AskUserQuestionForm ... />;
if (displayName === "ShowForm")         return <ShowFormInline ... />;

// Default: collapsible JSON view with input/result
return <GenericToolView ... />;
```

**Fire-and-forget tools** render entirely from `tool_use.input` — the `tool_result` text is ignored for display.

**Interactive tools** show a form/question UI while pending. Once the user submits, the answer is sent over WS, the backend resolves the future, and the tool result flows back to mark the call as complete.

## WebSocket Protocol

### Backend → Frontend

| `type` | Fields | Description |
|---|---|---|
| `stream_delta` | `text` | Partial text token (streaming) |
| `thinking_delta` | `text` | Partial thinking token (streaming) |
| `assistant_text` | `text` | Final assembled text block |
| `thinking` | `text` | Final thinking block |
| `tool_use` | `id`, `name`, `input` | Claude called a tool |
| `tool_result` | `tool_use_id`, `content`, `is_error` | Tool execution completed |
| `ask_user_question` | `question_id`, `questions` | Interactive: prompt user |
| `show_form` | `form_id`, `title`, `description`, `fields` | Interactive: show form |
| `result` | `duration_ms`, `cost`, `is_error`, `num_turns` | Agent turn finished |
| `error` | `message` | Error occurred |

### Frontend → Backend

| `type` | Fields | Description |
|---|---|---|
| `user_message` | `content` | User typed a message |
| `ask_user_response` | `question_id`, `answer` | User answered a question |
| `show_form_response` | `form_id`, `data` | User submitted a form |

## Complete Data Flow

```
User types message
  → Frontend sends {type: "user_message", content: "..."}
  → Backend calls client.query(content)
  → Claude decides to call mcp__web_demo__ShowChart
  → CLI routes to in-process MCP server
  → server.call_tool("ShowChart", args) invokes show_chart()
  → Handler returns {content: [{type: "text", text: "..."}]}
  → CLI receives result, continues conversation
  → SDK emits AssistantMessage (with ToolUseBlock) + UserMessage (with ToolResultBlock)
  → Backend forwards both as WS messages
  → Frontend renders chart from tool_use.input, marks call complete from tool_result
```

For interactive tools, the flow pauses at the handler:

```
  → server.call_tool("AskUserQuestion", args) invokes ask_user_question()
  → Handler creates Future, sends WS "ask_user_question" message
  → Handler awaits Future (CLI subprocess is blocked waiting for tool result)
  → Frontend renders question UI
  → User clicks an option
  → Frontend sends {type: "ask_user_response", question_id, answer}
  → Backend resolves Future with the answer
  → Handler returns, tool result flows back to CLI → Claude
```

## Reuse Checklist

To add custom tools in a new application:

1. **Define tools** with `@tool(name, description, json_schema)` — use closures if you need per-session state
2. **Bundle into a server** with `create_sdk_mcp_server(name, tools=[...])`
3. **Pass to SDK** via `ClaudeAgentOptions(mcp_servers={name: server}, allowed_tools=[...])` — remember the `mcp__{name}__{tool}` prefix
4. **Disable built-in tools** if you're replacing them (e.g., `disallowed_tools=["AskUserQuestion"]`)
5. **Forward messages** — iterate `client.receive_messages()` and route `ToolUseBlock`/`ToolResultBlock` to your UI layer
6. **For interactive tools** — use the `asyncio.Future` bridging pattern: create future in handler, send prompt to UI, resolve future when user responds
7. **Render in UI** — dispatch on tool name, render fire-and-forget tools from `input`, render interactive tools with submission callbacks
8. **Clean up** — cancel pending futures on disconnect
