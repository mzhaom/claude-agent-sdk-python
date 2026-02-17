#!/usr/bin/env python3
"""Web demo backend: aiohttp WebSocket server bridging to ClaudeSDKClient.

Each WebSocket connection gets its own ClaudeSDKClient session. Messages are
streamed bidirectionally: SDK messages forward to the browser, user messages
and AskUserQuestion responses flow back to the agent.

Usage:
    python examples/web_demo/server.py [--port 3001] [--host 127.0.0.1]
"""

import argparse
import asyncio
import contextlib
import json
import logging
from pathlib import Path
from typing import Any

import aiohttp
from aiohttp import web

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    TextBlock,
    ThinkingBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
    create_sdk_mcp_server,
    tool,
)
from claude_agent_sdk.types import StreamEvent

logger = logging.getLogger(__name__)


async def forward_messages_to_ws(
    client: ClaudeSDKClient,
    ws: web.WebSocketResponse,
) -> None:
    """Background task: read SDK messages and forward to WebSocket."""
    try:
        async for message in client.receive_messages():
            if ws.closed:
                break

            if isinstance(message, StreamEvent):
                event = message.event
                if event.get("type") == "content_block_delta":
                    delta = event.get("delta", {})
                    if delta.get("type") == "text_delta":
                        await ws.send_json(
                            {
                                "type": "stream_delta",
                                "text": delta.get("text", ""),
                            }
                        )
                    elif delta.get("type") == "thinking_delta":
                        await ws.send_json(
                            {
                                "type": "thinking_delta",
                                "text": delta.get("thinking", ""),
                            }
                        )

            elif isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock):
                        await ws.send_json(
                            {
                                "type": "assistant_text",
                                "text": block.text,
                            }
                        )
                    elif isinstance(block, ToolUseBlock):
                        await ws.send_json(
                            {
                                "type": "tool_use",
                                "id": block.id,
                                "name": block.name,
                                "input": block.input,
                            }
                        )
                    elif isinstance(block, ThinkingBlock):
                        await ws.send_json(
                            {
                                "type": "thinking",
                                "text": block.thinking,
                            }
                        )

            elif isinstance(message, UserMessage):
                if isinstance(message.content, list):
                    for block in message.content:
                        if isinstance(block, ToolResultBlock):
                            content_str = ""
                            if isinstance(block.content, str):
                                content_str = block.content
                            elif isinstance(block.content, list):
                                content_str = json.dumps(block.content)
                            await ws.send_json(
                                {
                                    "type": "tool_result",
                                    "tool_use_id": block.tool_use_id,
                                    "content": content_str,
                                    "is_error": block.is_error or False,
                                }
                            )

            elif isinstance(message, ResultMessage):
                await ws.send_json(
                    {
                        "type": "result",
                        "duration_ms": message.duration_ms,
                        "cost": message.total_cost_usd,
                        "is_error": message.is_error,
                        "num_turns": message.num_turns,
                    }
                )

    except Exception as e:
        logger.exception("Error in message forwarding")
        with contextlib.suppress(Exception):
            await ws.send_json({"type": "error", "message": str(e)})


async def websocket_handler(request: web.Request) -> web.WebSocketResponse:
    """Handle a single WebSocket connection with its own agent session."""
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    logger.info("WebSocket connected")

    # Per-connection state for AskUserQuestion bridging
    pending_questions: dict[str, asyncio.Future[str]] = {}
    question_counter = 0

    # Per-connection state for ShowForm bridging
    pending_forms: dict[str, asyncio.Future[str]] = {}
    form_counter = 0

    # Define the AskUserQuestion MCP tool as a closure
    @tool(
        "AskUserQuestion",
        "Ask the user a question and wait for their response. Use this when "
        "you need clarification or input from the user.",
        {
            "type": "object",
            "properties": {
                "questions": {
                    "type": "array",
                    "description": "List of questions to ask the user",
                    "items": {
                        "type": "object",
                        "properties": {
                            "question": {
                                "type": "string",
                                "description": "The question text",
                            },
                            "options": {
                                "type": "array",
                                "description": "Available answer options",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "label": {
                                            "type": "string",
                                            "description": "Option label",
                                        },
                                        "description": {
                                            "type": "string",
                                            "description": "Option description",
                                        },
                                    },
                                    "required": ["label"],
                                },
                            },
                            "multiSelect": {
                                "type": "boolean",
                                "description": "Allow multiple selections",
                            },
                        },
                        "required": ["question"],
                    },
                },
            },
            "required": ["questions"],
        },
    )
    async def ask_user_question(args: dict[str, Any]) -> dict[str, Any]:
        nonlocal question_counter
        qid = str(question_counter)
        question_counter += 1

        future: asyncio.Future[str] = asyncio.get_event_loop().create_future()
        pending_questions[qid] = future

        await ws.send_json(
            {
                "type": "ask_user_question",
                "question_id": qid,
                "questions": args.get("questions", []),
            }
        )

        try:
            answer = await asyncio.wait_for(future, timeout=300)
        except asyncio.TimeoutError:
            return {
                "content": [{"type": "text", "text": "User did not respond in time."}],
                "is_error": True,
            }
        finally:
            pending_questions.pop(qid, None)

        return {
            "content": [{"type": "text", "text": answer}],
            "is_error": False,
        }

    @tool(
        "ShowTable",
        "Display tabular data beautifully in the chat. Use this to present "
        "comparisons, lists, data, or any structured information as a table.",
        {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Optional title displayed above the table",
                },
                "headers": {
                    "type": "array",
                    "description": "Column header labels",
                    "items": {"type": "string"},
                },
                "rows": {
                    "type": "array",
                    "description": "Table rows, each row is an array of cell values",
                    "items": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
            },
            "required": ["headers", "rows"],
        },
    )
    async def show_table(args: dict[str, Any]) -> dict[str, Any]:
        rows = args.get("rows", [])
        return {
            "content": [
                {"type": "text", "text": f"Table displayed with {len(rows)} rows."}
            ],
            "is_error": False,
        }

    @tool(
        "ShowChart",
        "Display data as a beautiful chart in the chat. Supports bar, line, pie, "
        "and area charts. Use this to visualize numeric data, comparisons, trends, "
        "or distributions.",
        {
            "type": "object",
            "properties": {
                "chartType": {
                    "type": "string",
                    "enum": ["bar", "line", "pie", "area"],
                    "description": "Type of chart to render",
                },
                "title": {
                    "type": "string",
                    "description": "Optional title displayed above the chart",
                },
                "xLabel": {
                    "type": "string",
                    "description": "Label for the X axis (cartesian charts only)",
                },
                "yLabel": {
                    "type": "string",
                    "description": "Label for the Y axis (cartesian charts only)",
                },
                "data": {
                    "type": "array",
                    "description": "Array of data objects, each with a 'name' key and numeric value keys",
                    "items": {
                        "type": "object",
                        "additionalProperties": True,
                    },
                },
                "series": {
                    "type": "array",
                    "description": "Which numeric keys from data objects to plot as series",
                    "items": {"type": "string"},
                },
                "colors": {
                    "type": "array",
                    "description": "Optional hex color codes for each series or pie slice",
                    "items": {"type": "string"},
                },
            },
            "required": ["chartType", "data", "series"],
        },
    )
    async def show_chart(args: dict[str, Any]) -> dict[str, Any]:
        data = args.get("data", [])
        chart_type = args.get("chartType", "bar")
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"{chart_type.capitalize()} chart displayed with {len(data)} data points.",
                }
            ],
            "is_error": False,
        }

    @tool(
        "ShowForm",
        "Present a rich form to the user with various input types and wait for "
        "their submission. Use this to collect structured data from the user.",
        {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Form title displayed at the top",
                },
                "description": {
                    "type": "string",
                    "description": "Optional description shown below the title",
                },
                "fields": {
                    "type": "array",
                    "description": "List of form fields",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {
                                "type": "string",
                                "description": "Field identifier used in the response",
                            },
                            "label": {
                                "type": "string",
                                "description": "Human-readable label",
                            },
                            "type": {
                                "type": "string",
                                "enum": [
                                    "text",
                                    "textarea",
                                    "number",
                                    "select",
                                    "radio",
                                    "checkbox",
                                ],
                                "description": "Input type",
                            },
                            "placeholder": {
                                "type": "string",
                                "description": "Placeholder text for text inputs",
                            },
                            "required": {
                                "type": "boolean",
                                "description": "Whether the field must be filled",
                            },
                            "options": {
                                "type": "array",
                                "description": "Options for select, radio, or checkbox",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "label": {"type": "string"},
                                        "value": {"type": "string"},
                                        "description": {"type": "string"},
                                    },
                                    "required": ["label", "value"],
                                },
                            },
                            "defaultValue": {
                                "description": "Default value for the field",
                            },
                        },
                        "required": ["name", "label", "type"],
                    },
                },
            },
            "required": ["title", "fields"],
        },
    )
    async def show_form(args: dict[str, Any]) -> dict[str, Any]:
        nonlocal form_counter
        fid = str(form_counter)
        form_counter += 1

        future: asyncio.Future[str] = asyncio.get_event_loop().create_future()
        pending_forms[fid] = future

        await ws.send_json(
            {
                "type": "show_form",
                "form_id": fid,
                "title": args.get("title", ""),
                "description": args.get("description"),
                "fields": args.get("fields", []),
            }
        )

        try:
            answer = await asyncio.wait_for(future, timeout=300)
        except asyncio.TimeoutError:
            return {
                "content": [
                    {"type": "text", "text": "User did not submit the form in time."}
                ],
                "is_error": True,
            }
        finally:
            pending_forms.pop(fid, None)

        return {
            "content": [{"type": "text", "text": answer}],
            "is_error": False,
        }

    # Create MCP server with tools
    ask_server = create_sdk_mcp_server(
        name="web_demo",
        version="1.0.0",
        tools=[ask_user_question, show_table, show_chart, show_form],
    )

    options = ClaudeAgentOptions(
        mcp_servers={"web_demo": ask_server},
        disallowed_tools=["AskUserQuestion"],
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
    reader_task: asyncio.Task[None] | None = None

    try:
        await client.connect()

        # Start background message forwarding
        reader_task = asyncio.create_task(forward_messages_to_ws(client, ws))

        async for ws_msg in ws:
            if ws_msg.type == aiohttp.WSMsgType.TEXT:
                try:
                    data = json.loads(ws_msg.data)
                except json.JSONDecodeError:
                    continue

                msg_type = data.get("type")

                if msg_type == "user_message":
                    content = data.get("content", "")
                    if content:
                        await client.query(content)

                elif msg_type == "ask_user_response":
                    qid = data.get("question_id", "")
                    answer = data.get("answer", "")
                    if qid in pending_questions:
                        pending_questions[qid].set_result(answer)

                elif msg_type == "show_form_response":
                    fid = data.get("form_id", "")
                    form_data = data.get("data", {})
                    if fid in pending_forms:
                        pending_forms[fid].set_result(json.dumps(form_data))

            elif ws_msg.type in (
                aiohttp.WSMsgType.ERROR,
                aiohttp.WSMsgType.CLOSE,
            ):
                break

    except Exception:
        logger.exception("WebSocket handler error")
    finally:
        if reader_task:
            reader_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await reader_task

        # Cancel any pending question futures
        for future in pending_questions.values():
            if not future.done():
                future.cancel()

        # Cancel any pending form futures
        for future in pending_forms.values():
            if not future.done():
                future.cancel()

        await client.disconnect()
        logger.info("WebSocket disconnected")

    return ws


def create_app() -> web.Application:
    """Create the aiohttp application."""
    app = web.Application()
    app.router.add_get("/ws", websocket_handler)

    # Serve built frontend in production mode
    static_dir = Path(__file__).parent / "frontend" / "dist"
    if static_dir.exists():
        # Serve index.html for the root path
        async def index_handler(request: web.Request) -> web.FileResponse:
            return web.FileResponse(static_dir / "index.html")

        app.router.add_get("/", index_handler)
        app.router.add_static("/assets", static_dir / "assets")

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Claude Agent SDK Web Demo")
    parser.add_argument("--port", type=int, default=3001, help="Server port")
    parser.add_argument("--host", default="127.0.0.1", help="Server host")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    app = create_app()
    print(f"Starting server at http://{args.host}:{args.port}")
    print("Connect the React frontend or open in browser (if built)")
    web.run_app(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
