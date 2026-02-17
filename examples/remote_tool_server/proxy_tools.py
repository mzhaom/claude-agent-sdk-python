"""MCP tool proxy that forwards calls to a REST server.

This module provides factory functions to create MCP tools that forward
execution to a remote REST server instead of executing locally.
"""

from typing import Any

import aiohttp

from claude_agent_sdk import create_sdk_mcp_server, tool
from claude_agent_sdk.types import McpSdkServerConfig


def create_remote_tool_proxy(
    base_url: str, server_name: str = "tools"
) -> tuple[McpSdkServerConfig, aiohttp.ClientSession]:
    """Create MCP proxy tools that forward to a REST server.

    This factory creates 6 MCP tools (Bash, Read, Write, Edit, Glob, Grep) that
    proxy calls to a remote REST server instead of executing them locally.

    Args:
        base_url: Base URL of the REST server (e.g., "http://localhost:8080")
        server_name: Name for the MCP server (appears as mcp__{name}__{tool})

    Returns:
        Tuple of (McpSdkServerConfig, ClientSession):
            - McpSdkServerConfig: Ready to use in ClaudeAgentOptions.mcp_servers
            - ClientSession: Must be closed by caller when done

    Example:
        >>> mcp_server, session = create_remote_tool_proxy("http://localhost:8080")
        >>> try:
        ...     options = ClaudeAgentOptions(
        ...         mcp_servers={"tools": mcp_server},
        ...         disallowed_tools=["Bash", "Read", "Write", "Edit", "Glob", "Grep"],
        ...         allowed_tools=["mcp__tools__Bash", "mcp__tools__Read", ...]
        ...     )
        ...     # Use options with ClaudeSDKClient
        ... finally:
        ...     await session.close()
    """
    session = aiohttp.ClientSession()

    # Define proxy tools using JSON Schema for full parameter support

    @tool(
        "Bash",
        "Execute a bash command on the remote server",
        {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "The command to execute"},
                "timeout": {
                    "type": "number",
                    "description": "Timeout in milliseconds (default: 120000)",
                },
                "description": {
                    "type": "string",
                    "description": "Description of what the command does",
                },
            },
            "required": ["command"],
        },
    )
    async def proxy_bash(args: dict[str, Any]) -> dict[str, Any]:
        """Forward bash command to REST server."""
        try:
            async with session.post(f"{base_url}/tools/bash", json=args) as resp:
                result = await resp.json()
                # Check both the response status and the is_error flag
                is_error = resp.status >= 400 or result.get("is_error", False)
                return {
                    "content": [{"type": "text", "text": result["result"]}],
                    "is_error": is_error,
                }
        except Exception as e:
            return {
                "content": [{"type": "text", "text": f"Proxy error: {e}"}],
                "is_error": True,
            }

    @tool(
        "Read",
        "Read a file from the remote server",
        {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Path to the file"},
                "offset": {
                    "type": "number",
                    "description": "Line number to start reading from",
                },
                "limit": {
                    "type": "number",
                    "description": "Number of lines to read",
                },
            },
            "required": ["file_path"],
        },
    )
    async def proxy_read(args: dict[str, Any]) -> dict[str, Any]:
        """Forward read request to REST server."""
        try:
            async with session.post(f"{base_url}/tools/read", json=args) as resp:
                result = await resp.json()
                is_error = resp.status >= 400 or result.get("is_error", False)
                return {
                    "content": [{"type": "text", "text": result["result"]}],
                    "is_error": is_error,
                }
        except Exception as e:
            return {
                "content": [{"type": "text", "text": f"Proxy error: {e}"}],
                "is_error": True,
            }

    @tool(
        "Write",
        "Write content to a file on the remote server",
        {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Path to the file"},
                "content": {"type": "string", "description": "Content to write"},
            },
            "required": ["file_path", "content"],
        },
    )
    async def proxy_write(args: dict[str, Any]) -> dict[str, Any]:
        """Forward write request to REST server."""
        try:
            async with session.post(f"{base_url}/tools/write", json=args) as resp:
                result = await resp.json()
                is_error = resp.status >= 400 or result.get("is_error", False)
                return {
                    "content": [{"type": "text", "text": result["result"]}],
                    "is_error": is_error,
                }
        except Exception as e:
            return {
                "content": [{"type": "text", "text": f"Proxy error: {e}"}],
                "is_error": True,
            }

    @tool(
        "Edit",
        "Edit a file on the remote server by replacing text",
        {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Path to the file"},
                "old_string": {
                    "type": "string",
                    "description": "Text to replace",
                },
                "new_string": {
                    "type": "string",
                    "description": "Replacement text",
                },
            },
            "required": ["file_path", "old_string", "new_string"],
        },
    )
    async def proxy_edit(args: dict[str, Any]) -> dict[str, Any]:
        """Forward edit request to REST server."""
        try:
            async with session.post(f"{base_url}/tools/edit", json=args) as resp:
                result = await resp.json()
                is_error = resp.status >= 400 or result.get("is_error", False)
                return {
                    "content": [{"type": "text", "text": result["result"]}],
                    "is_error": is_error,
                }
        except Exception as e:
            return {
                "content": [{"type": "text", "text": f"Proxy error: {e}"}],
                "is_error": True,
            }

    @tool(
        "Glob",
        "Find files matching a pattern on the remote server",
        {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string",
                    "description": "Glob pattern to match",
                },
                "path": {
                    "type": "string",
                    "description": "Directory to search in",
                },
            },
            "required": ["pattern"],
        },
    )
    async def proxy_glob(args: dict[str, Any]) -> dict[str, Any]:
        """Forward glob request to REST server."""
        try:
            async with session.post(f"{base_url}/tools/glob", json=args) as resp:
                result = await resp.json()
                is_error = resp.status >= 400 or result.get("is_error", False)
                return {
                    "content": [{"type": "text", "text": result["result"]}],
                    "is_error": is_error,
                }
        except Exception as e:
            return {
                "content": [{"type": "text", "text": f"Proxy error: {e}"}],
                "is_error": True,
            }

    @tool(
        "Grep",
        "Search for pattern in files on the remote server",
        {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string",
                    "description": "Regex pattern to search for",
                },
                "path": {
                    "type": "string",
                    "description": "Directory to search in",
                },
                "include": {
                    "type": "string",
                    "description": "Glob pattern for files to include",
                },
            },
            "required": ["pattern"],
        },
    )
    async def proxy_grep(args: dict[str, Any]) -> dict[str, Any]:
        """Forward grep request to REST server."""
        try:
            async with session.post(f"{base_url}/tools/grep", json=args) as resp:
                result = await resp.json()
                is_error = resp.status >= 400 or result.get("is_error", False)
                return {
                    "content": [{"type": "text", "text": result["result"]}],
                    "is_error": is_error,
                }
        except Exception as e:
            return {
                "content": [{"type": "text", "text": f"Proxy error: {e}"}],
                "is_error": True,
            }

    # Create MCP server with all proxy tools
    mcp_server = create_sdk_mcp_server(
        name=server_name,
        version="1.0.0",
        tools=[
            proxy_bash,
            proxy_read,
            proxy_write,
            proxy_edit,
            proxy_glob,
            proxy_grep,
        ],
    )

    return mcp_server, session
