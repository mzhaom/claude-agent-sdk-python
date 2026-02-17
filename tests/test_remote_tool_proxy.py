"""Unit tests for remote tool proxy.

These tests verify the REST server and MCP proxy tools work correctly
without requiring an API key or network access.
"""

import asyncio
import tempfile
from pathlib import Path
from typing import Any

import pytest

# Import aiohttp only if available
pytest.importorskip("aiohttp")

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from examples.remote_tool_server.proxy_tools import create_remote_tool_proxy
from examples.remote_tool_server.server import create_app


@pytest.mark.asyncio
async def test_proxy_tool_creation():
    """Test that proxy factory creates valid MCP server config."""
    mcp_server, session = create_remote_tool_proxy("http://localhost:8080")

    try:
        # Verify structure
        assert mcp_server["type"] == "sdk"
        assert mcp_server["name"] == "tools"
        assert "instance" in mcp_server

        # Get server instance
        server = mcp_server["instance"]

        # Verify we can list tools
        from mcp.types import ListToolsRequest

        assert ListToolsRequest in server.request_handlers
        list_handler = server.request_handlers[ListToolsRequest]
        request = ListToolsRequest(method="tools/list")
        response = await list_handler(request)

        # Should have 6 tools
        assert len(response.root.tools) == 6

        # Verify tool names
        tool_names = {t.name for t in response.root.tools}
        assert tool_names == {"Bash", "Read", "Write", "Edit", "Glob", "Grep"}

    finally:
        await session.close()


@pytest.mark.asyncio
async def test_proxy_tool_schemas():
    """Test that proxy tools have correct JSON schemas."""
    mcp_server, session = create_remote_tool_proxy("http://localhost:8080")

    try:
        server = mcp_server["instance"]

        # List tools
        from mcp.types import ListToolsRequest

        list_handler = server.request_handlers[ListToolsRequest]
        request = ListToolsRequest(method="tools/list")
        response = await list_handler(request)

        # Check each tool schema
        tools_by_name = {t.name: t for t in response.root.tools}

        # Bash should have command (required), timeout and description (optional)
        bash_tool = tools_by_name["Bash"]
        assert bash_tool.inputSchema["type"] == "object"
        assert "command" in bash_tool.inputSchema["required"]
        assert "command" in bash_tool.inputSchema["properties"]
        assert "timeout" in bash_tool.inputSchema["properties"]

        # Read should have file_path (required), offset and limit (optional)
        read_tool = tools_by_name["Read"]
        assert "file_path" in read_tool.inputSchema["required"]
        assert "offset" in read_tool.inputSchema["properties"]
        assert "limit" in read_tool.inputSchema["properties"]

        # Write should have file_path and content (both required)
        write_tool = tools_by_name["Write"]
        assert set(write_tool.inputSchema["required"]) == {"file_path", "content"}

        # Edit should have file_path, old_string, new_string (all required)
        edit_tool = tools_by_name["Edit"]
        assert set(edit_tool.inputSchema["required"]) == {
            "file_path",
            "old_string",
            "new_string",
        }

        # Glob should have pattern (required), path (optional)
        glob_tool = tools_by_name["Glob"]
        assert glob_tool.inputSchema["required"] == ["pattern"]
        assert "path" in glob_tool.inputSchema["properties"]

        # Grep should have pattern (required), path and include (optional)
        grep_tool = tools_by_name["Grep"]
        assert grep_tool.inputSchema["required"] == ["pattern"]
        assert "path" in grep_tool.inputSchema["properties"]
        assert "include" in grep_tool.inputSchema["properties"]

    finally:
        await session.close()


@pytest.mark.asyncio
async def test_server_bash_endpoint():
    """Test bash endpoint with test client."""
    with tempfile.TemporaryDirectory() as tmpdir:
        app = create_app(working_dir=tmpdir)

        async with TestClient(TestServer(app)) as client:
            # Test successful command
            resp = await client.post(
                "/tools/bash", json={"command": "echo 'Hello World'"}
            )
            assert resp.status == 200
            data = await resp.json()
            assert data["success"] is True
            assert "Hello World" in data["result"]
            assert data["is_error"] is False

            # Test failing command
            resp = await client.post(
                "/tools/bash", json={"command": "exit 1"}
            )
            assert resp.status == 200
            data = await resp.json()
            assert data["success"] is False
            assert data["is_error"] is True


@pytest.mark.asyncio
async def test_server_read_endpoint():
    """Test read endpoint with test client."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create test file
        test_file = Path(tmpdir) / "test.txt"
        test_file.write_text("Line 1\nLine 2\nLine 3\n")

        app = create_app(working_dir=tmpdir)

        async with TestClient(TestServer(app)) as client:
            # Test reading file
            resp = await client.post("/tools/read", json={"file_path": "test.txt"})
            assert resp.status == 200
            data = await resp.json()
            assert data["success"] is True
            assert "Line 1" in data["result"]
            assert "Line 2" in data["result"]
            assert data["is_error"] is False

            # Test with offset and limit
            resp = await client.post(
                "/tools/read", json={"file_path": "test.txt", "offset": 1, "limit": 1}
            )
            assert resp.status == 200
            data = await resp.json()
            assert "Line 2" in data["result"]
            assert "Line 1" not in data["result"]

            # Test file not found
            resp = await client.post(
                "/tools/read", json={"file_path": "nonexistent.txt"}
            )
            assert resp.status == 404
            data = await resp.json()
            assert data["success"] is False
            assert data["is_error"] is True


@pytest.mark.asyncio
async def test_server_write_endpoint():
    """Test write endpoint with test client."""
    with tempfile.TemporaryDirectory() as tmpdir:
        app = create_app(working_dir=tmpdir)

        async with TestClient(TestServer(app)) as client:
            # Test writing file
            resp = await client.post(
                "/tools/write",
                json={"file_path": "new_file.txt", "content": "Test content"},
            )
            assert resp.status == 200
            data = await resp.json()
            assert data["success"] is True
            assert data["is_error"] is False

            # Verify file was created
            test_file = Path(tmpdir) / "new_file.txt"
            assert test_file.exists()
            assert test_file.read_text() == "Test content"

            # Test writing to subdirectory (should create dirs)
            resp = await client.post(
                "/tools/write",
                json={"file_path": "subdir/file.txt", "content": "Nested content"},
            )
            assert resp.status == 200
            data = await resp.json()
            assert data["success"] is True

            # Verify nested file
            nested_file = Path(tmpdir) / "subdir" / "file.txt"
            assert nested_file.exists()
            assert nested_file.read_text() == "Nested content"


@pytest.mark.asyncio
async def test_server_edit_endpoint():
    """Test edit endpoint with test client."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create test file
        test_file = Path(tmpdir) / "edit_test.txt"
        test_file.write_text("Hello World\nGoodbye World\n")

        app = create_app(working_dir=tmpdir)

        async with TestClient(TestServer(app)) as client:
            # Test editing file
            resp = await client.post(
                "/tools/edit",
                json={
                    "file_path": "edit_test.txt",
                    "old_string": "Hello",
                    "new_string": "Hi",
                },
            )
            assert resp.status == 200
            data = await resp.json()
            assert data["success"] is True
            assert data["is_error"] is False

            # Verify edit
            content = test_file.read_text()
            assert "Hi World" in content
            assert "Goodbye World" in content

            # Test string not found
            resp = await client.post(
                "/tools/edit",
                json={
                    "file_path": "edit_test.txt",
                    "old_string": "Nonexistent",
                    "new_string": "Something",
                },
            )
            assert resp.status == 200
            data = await resp.json()
            assert data["success"] is False
            assert data["is_error"] is True


@pytest.mark.asyncio
async def test_server_glob_endpoint():
    """Test glob endpoint with test client."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create test files
        (Path(tmpdir) / "file1.txt").touch()
        (Path(tmpdir) / "file2.txt").touch()
        (Path(tmpdir) / "file3.py").touch()
        (Path(tmpdir) / "subdir").mkdir()
        (Path(tmpdir) / "subdir" / "file4.txt").touch()

        app = create_app(working_dir=tmpdir)

        async with TestClient(TestServer(app)) as client:
            # Test glob pattern
            resp = await client.post("/tools/glob", json={"pattern": "*.txt"})
            assert resp.status == 200
            data = await resp.json()
            assert data["success"] is True
            assert "file1.txt" in data["result"]
            assert "file2.txt" in data["result"]
            assert "file3.py" not in data["result"]

            # Test recursive glob
            resp = await client.post("/tools/glob", json={"pattern": "**/*.txt"})
            assert resp.status == 200
            data = await resp.json()
            assert data["success"] is True
            assert "file1.txt" in data["result"]
            assert "file4.txt" in data["result"] or "subdir/file4.txt" in data["result"]


@pytest.mark.asyncio
async def test_server_grep_endpoint():
    """Test grep endpoint with test client."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create test files
        (Path(tmpdir) / "file1.txt").write_text("Hello World\nTest line\n")
        (Path(tmpdir) / "file2.txt").write_text("Another test\nGoodbye\n")

        app = create_app(working_dir=tmpdir)

        async with TestClient(TestServer(app)) as client:
            # Test grep pattern
            resp = await client.post("/tools/grep", json={"pattern": "test"})
            assert resp.status == 200
            data = await resp.json()
            assert data["success"] is True
            assert "test" in data["result"].lower()

            # Test with include pattern
            resp = await client.post(
                "/tools/grep", json={"pattern": "Hello", "include": "*.txt"}
            )
            assert resp.status == 200
            data = await resp.json()
            assert data["success"] is True
            assert "Hello" in data["result"]

            # Test no matches
            resp = await client.post(
                "/tools/grep", json={"pattern": "nonexistent-pattern-xyz"}
            )
            assert resp.status == 200
            data = await resp.json()
            assert data["success"] is True
            assert "No matches found" in data["result"]


@pytest.mark.asyncio
async def test_proxy_forwards_to_server():
    """Test that proxy tools correctly forward to server."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Start test server
        app = create_app(working_dir=tmpdir)

        async with TestClient(TestServer(app)) as test_client:
            # Get the server URL
            base_url = f"http://{test_client.host}:{test_client.port}"

            # Create proxy pointing at test server
            mcp_server, session = create_remote_tool_proxy(base_url)

            try:
                server = mcp_server["instance"]

                # Call Bash tool via proxy
                from mcp.types import CallToolRequest, CallToolRequestParams

                call_handler = server.request_handlers[CallToolRequest]

                bash_request = CallToolRequest(
                    method="tools/call",
                    params=CallToolRequestParams(
                        name="Bash", arguments={"command": "echo 'Proxy test'"}
                    ),
                )
                result = await call_handler(bash_request)

                # Verify result came from server
                assert "Proxy test" in result.root.content[0].text
                assert result.root.isError is False

            finally:
                await session.close()


@pytest.mark.asyncio
async def test_proxy_error_handling():
    """Test that proxy handles server errors correctly."""
    # Create proxy pointing at invalid URL
    mcp_server, session = create_remote_tool_proxy("http://localhost:9999")

    try:
        server = mcp_server["instance"]

        # Try to call a tool (should fail to connect)
        from mcp.types import CallToolRequest, CallToolRequestParams

        call_handler = server.request_handlers[CallToolRequest]

        bash_request = CallToolRequest(
            method="tools/call",
            params=CallToolRequestParams(
                name="Bash", arguments={"command": "echo test"}
            ),
        )
        result = await call_handler(bash_request)

        # Should return error
        assert result.root.isError is True
        assert "Proxy error" in result.root.content[0].text

    finally:
        await session.close()


@pytest.mark.asyncio
async def test_health_endpoint():
    """Test health check endpoint."""
    app = create_app()

    async with TestClient(TestServer(app)) as client:
        resp = await client.get("/health")
        assert resp.status == 200
        data = await resp.json()
        assert data["status"] == "healthy"
