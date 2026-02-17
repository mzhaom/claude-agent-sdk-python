# Web Demo: React + Claude Agent SDK

A browser-based chat interface that demonstrates the Python Agent SDK's
streaming, tool-call visualization, multi-turn conversation, and interactive
`AskUserQuestion` capabilities.

```
Browser (React)  <── WebSocket ──>  Python aiohttp server  <──>  ClaudeSDKClient  <──>  Claude CLI
```

## How It Works

### Backend (`server.py`)

Each WebSocket connection gets its own `ClaudeSDKClient` session. Two
concurrent loops run for the lifetime of the connection:

1. **Message forwarding** — A background task iterates over
   `client.receive_messages()` and translates SDK message types into JSON
   frames sent to the browser:

   | SDK type | WebSocket `type` | What it carries |
   |---|---|---|
   | `StreamEvent` (`content_block_delta`) | `stream_delta` | Incremental text as Claude generates it |
   | `AssistantMessage` / `TextBlock` | `assistant_text` | Final text of a content block |
   | `AssistantMessage` / `ToolUseBlock` | `tool_use` | Tool name, id, and input |
   | `AssistantMessage` / `ThinkingBlock` | `thinking` | Extended-thinking content |
   | `UserMessage` / `ToolResultBlock` | `tool_result` | Output from a tool execution |
   | `ResultMessage` | `result` | Turn-complete signal with cost and duration |

2. **WebSocket reader** — Listens for incoming browser messages and routes
   them:
   - `user_message` → `client.query(content)` starts a new agent turn.
   - `ask_user_response` → resolves the `asyncio.Future` that the
     `AskUserQuestion` MCP tool is awaiting.

### AskUserQuestion via MCP Tool

The built-in `AskUserQuestion` tool is designed for terminal UIs and cannot
collect input from a browser. The demo replaces it with a custom MCP tool
(`mcp__web_demo__AskUserQuestion`) that:

1. Sends the question payload to the frontend over WebSocket.
2. Blocks (via `asyncio.Future`) until the user submits an answer.
3. Returns the answer as the tool result so the agent loop continues.

The built-in version is disabled with `disallowed_tools=["AskUserQuestion"]`,
and the MCP version is pre-approved with
`allowed_tools=["mcp__web_demo__AskUserQuestion"]`.

### Frontend (`frontend/`)

A Vite + React + TypeScript app with no external UI libraries.

- **State management** — `useReducer` with an `AppState` that tracks messages,
  streaming buffers, connection status, and pending questions.
- **Real-time streaming** — `stream_delta` events append to a buffer displayed
  with a blinking cursor. When the final `assistant_text` arrives, the buffer
  is flushed and the complete text is stored in the message list.
- **Tool call cards** — Collapsible cards show tool name, input, and result.
  Common tools (Bash, Read, Glob, etc.) have a compact input display.
- **AskUserQuestion UI** — Renders as a modal overlay with radio/checkbox
  options and a free-text fallback. Submitting resolves the server-side future.
- **Input bar** — Disabled while the agent is running or a question is pending;
  re-enabled when a `result` message arrives.

### WebSocket Protocol

**Client to server:**

```jsonc
{"type": "user_message", "content": "List files in the current directory"}
{"type": "ask_user_response", "question_id": "0", "answer": "Option A"}
```

**Server to client:**

```jsonc
{"type": "stream_delta", "text": "Hel"}
{"type": "assistant_text", "text": "Hello! Let me check that for you."}
{"type": "tool_use", "id": "tu_1", "name": "Bash", "input": {"command": "ls"}}
{"type": "tool_result", "tool_use_id": "tu_1", "content": "file.txt\n", "is_error": false}
{"type": "thinking", "text": "The user wants to see the directory listing..."}
{"type": "ask_user_question", "question_id": "0", "questions": [{"question": "Which file?", "options": [{"label": "A"}, {"label": "B"}]}]}
{"type": "result", "duration_ms": 4200, "cost": 0.003, "is_error": false}
{"type": "error", "message": "Something went wrong"}
```

## Running the Demo

### Prerequisites

- Python 3.10+
- Node.js 18+
- The SDK installed (e.g. `pip install -e '.[remote-tools]'` from the repo root)
- An active Claude CLI login (`claude login`) or `ANTHROPIC_API_KEY` set

### Quick Start (using `run.sh`)

```bash
cd examples/web_demo

# Dev mode — backend + Vite with hot reload
./run.sh dev           # open http://localhost:3000

# Production mode — build frontend, serve from Python
./run.sh prod          # open http://localhost:3001

# Other commands
./run.sh status        # show running processes
./run.sh stop          # stop everything
./run.sh build         # build frontend only
```

Override ports with environment variables:

```bash
BACKEND_PORT=8080 FRONTEND_PORT=8081 ./run.sh dev
```

Both `dev` and `prod` run in the foreground — press Ctrl+C to stop, or use
`./run.sh stop` from another terminal. PID files (`.backend.pid`,
`.frontend.pid`) track the processes.

### Manual Setup

If you prefer to manage the processes yourself:

**Development (two terminals):**

```bash
# Terminal 1 — Python backend
python examples/web_demo/server.py --port 3001

# Terminal 2 — Vite dev server with hot reload
cd examples/web_demo/frontend
npm install
npm run dev
```

Open **http://localhost:3000**. Vite proxies `/ws` to the Python backend on
port 3001 (configured in `vite.config.ts`).

**Production (single server):**

```bash
# Build the frontend
cd examples/web_demo/frontend
npm install
npm run build          # outputs to frontend/dist/

# Serve everything from the Python server
cd ../../..
python examples/web_demo/server.py --port 3001
```

Open **http://localhost:3001**. The Python server serves the built frontend
from `frontend/dist/` and handles WebSocket connections on `/ws`.

## Testing It

1. **Basic conversation** — Send "What is 2 + 2?" and verify text streams in
   character-by-character, then finalizes.

2. **Tool calls** — Send "List the files in the current directory". You should
   see a collapsible Bash or Glob tool-call card with the command input and
   its output.

3. **Multi-turn** — After the first turn completes (input bar re-enables),
   send a follow-up like "Now create a file called hello.txt with a greeting".
   The conversation context is preserved.

4. **AskUserQuestion** — Send a prompt that encourages Claude to ask for
   clarification, e.g. "Help me set up a new project" or "I'd like to
   refactor some code". A modal should appear with the question; submit an
   answer and the agent continues.

5. **Thinking blocks** — If extended thinking is enabled, collapsible thinking
   blocks appear above the assistant's response.

6. **Error handling** — Stop the backend while the frontend is connected. The
   status dot turns red and the input bar shows "Connecting...".

## File Overview

```
examples/web_demo/
├── __init__.py                          # Package marker
├── server.py                            # aiohttp WebSocket backend (~320 lines)
├── run.sh                               # Start/stop script (dev, prod, stop, build, status)
├── README.md                            # This file
└── frontend/
    ├── package.json                     # React + Vite dependencies
    ├── tsconfig.json                    # TypeScript config
    ├── vite.config.ts                   # Vite config with /ws proxy
    ├── index.html                       # HTML shell
    └── src/
        ├── main.tsx                     # React entry point
        ├── App.tsx                      # Main component, reducer, WebSocket hook
        ├── App.css                      # All styles
        └── components/
            ├── ToolCall.tsx             # Collapsible tool-call card
            └── AskUserQuestion.tsx      # Question modal with options
```

## Future Improvements

- **Markdown rendering** — Render assistant text as Markdown instead of
  preformatted text (e.g. with `react-markdown`).
- **Session persistence** — Use the SDK's `resume` option to reconnect to a
  previous conversation after a page refresh.
- **Reconnection** — Automatically reconnect the WebSocket with exponential
  backoff when the connection drops.
- **Multiple conversations** — Support tabs or a sidebar to switch between
  independent agent sessions.
- **File preview** — Detect when tool results contain file contents and render
  them with syntax highlighting.
- **Cost and token display** — Show per-turn cost, token usage, and cumulative
  totals from `ResultMessage` data.
- **Configurable options** — Add UI controls for model selection, system
  prompt, permission mode, and thinking/effort settings.
- **Mobile layout** — The current CSS works at narrow widths but could benefit
  from touch-friendly targets and responsive adjustments.
- **Abort / interrupt** — Wire up a "Stop" button to `client.interrupt()` so
  the user can cancel long-running agent turns.
