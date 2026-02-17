#!/usr/bin/env python3
"""Example: Remote Tool Execution via REST Proxy.

This example demonstrates how to replace Claude Code's built-in tools with a
client-server architecture. A REST server processes tool calls, and the agent
sends them as HTTP requests instead of executing them locally.

This approach enables:
- Running tools on a different machine
- Sandboxing tool execution
- Centralized logging and monitoring
- Custom security policies

Prerequisites:
    pip install 'claude-agent-sdk[remote-tools]'

Usage:
    python -m examples.remote_tool_server.run_example
"""

import asyncio
import os
import tempfile

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient

from .proxy_tools import create_remote_tool_proxy
from .server import create_app, start_server, stop_server


def display_message(msg):
    """Display message content in a clean format."""
    from claude_agent_sdk import (
        AssistantMessage,
        ResultMessage,
        TextBlock,
        ToolResultBlock,
        ToolUseBlock,
        UserMessage,
    )

    if isinstance(msg, UserMessage):
        for block in msg.content:
            if isinstance(block, TextBlock):
                print(f"User: {block.text}")
            elif isinstance(block, ToolResultBlock):
                print(
                    f"Tool Result: {block.content[:100] if block.content else 'None'}..."
                )
    elif isinstance(msg, AssistantMessage):
        for block in msg.content:
            if isinstance(block, TextBlock):
                print(f"Claude: {block.text}")
            elif isinstance(block, ToolUseBlock):
                print(f"Using tool: {block.name}")
                if block.input:
                    # Show which tool is being called
                    if "command" in block.input:
                        print(f"  Command: {block.input['command']}")
                    elif "file_path" in block.input:
                        print(f"  File: {block.input['file_path']}")
                    elif "pattern" in block.input:
                        print(f"  Pattern: {block.input['pattern']}")
    elif isinstance(msg, ResultMessage):
        print("\n" + "=" * 50)
        print("Result ended")
        if msg.total_cost_usd:
            print(f"Cost: ${msg.total_cost_usd:.6f}")
        print("=" * 50)


async def main():
    """Run the remote tool execution example."""
    # Check for API key
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Error: ANTHROPIC_API_KEY environment variable not set")
        print("Please set it to run this example:")
        print("  export ANTHROPIC_API_KEY='your-api-key'")
        return

    # Create a temporary working directory for the server
    with tempfile.TemporaryDirectory() as tmpdir:
        print(f"Working directory: {tmpdir}")

        # 1. Start REST server on random port
        print("\n[1/4] Starting REST server...")
        app = create_app(working_dir=tmpdir)
        runner, port = await start_server(app, host="127.0.0.1", port=0)
        base_url = f"http://127.0.0.1:{port}"
        print(f"  Server running at {base_url}")

        # 2. Create MCP proxy pointing at the server
        print("\n[2/4] Creating MCP proxy tools...")
        mcp_server, session = create_remote_tool_proxy(base_url, server_name="tools")
        print("  Proxy tools created")

        # 3. Configure ClaudeAgentOptions to use proxy tools instead of built-ins
        print("\n[3/4] Configuring Claude SDK...")
        options = ClaudeAgentOptions(
            # Add the MCP server
            mcp_servers={"tools": mcp_server},
            # Disable built-in tools
            disallowed_tools=["Bash", "Read", "Write", "Edit", "Glob", "Grep"],
            # Allow the proxy versions (pre-approve to avoid permission prompts)
            allowed_tools=[
                "mcp__tools__Bash",
                "mcp__tools__Read",
                "mcp__tools__Write",
                "mcp__tools__Edit",
                "mcp__tools__Glob",
                "mcp__tools__Grep",
            ],
        )
        print("  Configuration ready")

        try:
            # 4. Run query with the proxy tools
            print("\n[4/4] Running example query...")
            print("\n" + "=" * 50)
            print("Query: Create a file test.txt, write 'Hello Remote Tools!' to it,")
            print("       then read it back and show me the contents")
            print("=" * 50 + "\n")

            async with ClaudeSDKClient(options=options) as client:
                await client.query(
                    "Create a file called test.txt, write 'Hello Remote Tools!' to it, "
                    "then read it back and show me the contents"
                )

                async for message in client.receive_response():
                    display_message(message)

            print("\n✓ Example completed successfully!")
            print("\nNote: All tool calls went through the REST server instead of")
            print("executing locally. Check the server logs above to see the requests.")

        finally:
            # 5. Clean up
            print("\n[Cleanup] Shutting down...")
            await session.close()
            await stop_server(runner)
            print("  Server stopped")


if __name__ == "__main__":
    asyncio.run(main())
