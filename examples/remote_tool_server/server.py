"""REST server implementing tool endpoints for remote execution.

This module provides an aiohttp-based REST server that implements endpoints
for executing tools (Bash, Read, Write, Edit, Glob, Grep) remotely.
"""

import asyncio
import json
import re
from pathlib import Path
from typing import Any

from aiohttp import web


def create_app(working_dir: str | None = None) -> web.Application:
    """Create aiohttp application with tool endpoints.

    Args:
        working_dir: Working directory for tool execution (defaults to cwd)

    Returns:
        Configured aiohttp application
    """
    app = web.Application()
    app["working_dir"] = Path(working_dir or ".").resolve()

    # Register routes
    app.router.add_post("/tools/bash", handle_bash)
    app.router.add_post("/tools/read", handle_read)
    app.router.add_post("/tools/write", handle_write)
    app.router.add_post("/tools/edit", handle_edit)
    app.router.add_post("/tools/glob", handle_glob)
    app.router.add_post("/tools/grep", handle_grep)
    app.router.add_get("/health", handle_health)

    return app


async def start_server(
    app: web.Application, host: str = "127.0.0.1", port: int = 0
) -> tuple[web.AppRunner, int]:
    """Start the aiohttp server.

    Args:
        app: aiohttp application
        host: Host to bind to
        port: Port to bind to (0 for OS-assigned)

    Returns:
        Tuple of (AppRunner, actual_port)
    """
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host, port)
    await site.start()

    # Get actual port if port=0
    actual_port = site._server.sockets[0].getsockname()[1]  # type: ignore
    return runner, actual_port


async def stop_server(runner: web.AppRunner) -> None:
    """Stop the aiohttp server.

    Args:
        runner: AppRunner instance from start_server
    """
    await runner.cleanup()


# --- Tool Handlers ---


async def handle_health(request: web.Request) -> web.Response:
    """Health check endpoint."""
    return web.json_response({"status": "healthy"})


async def handle_bash(request: web.Request) -> web.Response:
    """Execute a bash command.

    Input: {"command": str, "timeout": int?, "description": str?}
    """
    try:
        data = await request.json()
        command = data["command"]
        timeout = data.get("timeout", 120000) / 1000  # Convert ms to seconds
        working_dir = request.app["working_dir"]

        # Create subprocess
        proc = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=working_dir,
        )

        # Wait with timeout
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=timeout
            )
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return web.json_response(
                {
                    "success": False,
                    "result": f"Command timed out after {timeout}s",
                    "is_error": True,
                }
            )

        # Combine output
        output = stdout.decode("utf-8", errors="replace")
        if stderr:
            output += "\n" + stderr.decode("utf-8", errors="replace")

        return web.json_response(
            {
                "success": proc.returncode == 0,
                "result": output,
                "is_error": proc.returncode != 0,
            }
        )

    except Exception as e:
        return web.json_response(
            {"success": False, "result": str(e), "is_error": True}, status=500
        )


async def handle_read(request: web.Request) -> web.Response:
    """Read a file with line numbers.

    Input: {"file_path": str, "offset": int?, "limit": int?}
    """
    try:
        data = await request.json()
        file_path = Path(data["file_path"])
        offset = data.get("offset", 0)
        limit = data.get("limit")

        # Resolve relative paths against working_dir
        if not file_path.is_absolute():
            file_path = request.app["working_dir"] / file_path

        if not file_path.exists():
            return web.json_response(
                {
                    "success": False,
                    "result": f"File not found: {file_path}",
                    "is_error": True,
                },
                status=404,
            )

        # Read file with line numbers (cat -n format)
        with file_path.open("r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()

        # Apply offset and limit
        start = max(0, offset)
        end = start + limit if limit else len(lines)
        lines_to_show = lines[start:end]

        # Format with line numbers
        result_lines = []
        for i, line in enumerate(lines_to_show, start=start + 1):
            # Remove trailing newline, add line number
            line_content = line.rstrip("\n")
            result_lines.append(f"{i:6d}\t{line_content}")

        result = "\n".join(result_lines)

        return web.json_response({"success": True, "result": result, "is_error": False})

    except Exception as e:
        return web.json_response(
            {"success": False, "result": str(e), "is_error": True}, status=500
        )


async def handle_write(request: web.Request) -> web.Response:
    """Write content to a file.

    Input: {"file_path": str, "content": str}
    """
    try:
        data = await request.json()
        file_path = Path(data["file_path"])
        content = data["content"]

        # Resolve relative paths
        if not file_path.is_absolute():
            file_path = request.app["working_dir"] / file_path

        # Create parent directories
        file_path.parent.mkdir(parents=True, exist_ok=True)

        # Write file
        file_path.write_text(content, encoding="utf-8")

        return web.json_response(
            {
                "success": True,
                "result": f"Successfully wrote to {file_path}",
                "is_error": False,
            }
        )

    except Exception as e:
        return web.json_response(
            {"success": False, "result": str(e), "is_error": True}, status=500
        )


async def handle_edit(request: web.Request) -> web.Response:
    """Edit a file by replacing old_string with new_string.

    Input: {"file_path": str, "old_string": str, "new_string": str}
    """
    try:
        data = await request.json()
        file_path = Path(data["file_path"])
        old_string = data["old_string"]
        new_string = data["new_string"]

        # Resolve relative paths
        if not file_path.is_absolute():
            file_path = request.app["working_dir"] / file_path

        if not file_path.exists():
            return web.json_response(
                {
                    "success": False,
                    "result": f"File not found: {file_path}",
                    "is_error": True,
                },
                status=404,
            )

        # Read file
        content = file_path.read_text(encoding="utf-8")

        # Check if old_string exists
        if old_string not in content:
            return web.json_response(
                {
                    "success": False,
                    "result": f"String not found in file: {old_string[:100]}",
                    "is_error": True,
                }
            )

        # Replace (only first occurrence to match Edit tool behavior)
        new_content = content.replace(old_string, new_string, 1)

        # Write back
        file_path.write_text(new_content, encoding="utf-8")

        return web.json_response(
            {
                "success": True,
                "result": f"Successfully edited {file_path}",
                "is_error": False,
            }
        )

    except Exception as e:
        return web.json_response(
            {"success": False, "result": str(e), "is_error": True}, status=500
        )


async def handle_glob(request: web.Request) -> web.Response:
    """Find files matching a glob pattern.

    Input: {"pattern": str, "path": str?}
    """
    try:
        data = await request.json()
        pattern = data["pattern"]
        search_path = data.get("path")

        # Determine search directory
        if search_path:
            base_path = Path(search_path)
            if not base_path.is_absolute():
                base_path = request.app["working_dir"] / base_path
        else:
            base_path = request.app["working_dir"]

        # Find matching files
        matches = sorted(base_path.glob(pattern))

        # Format results (relative paths)
        result_lines = []
        for match in matches:
            try:
                rel_path = match.relative_to(base_path)
                result_lines.append(str(rel_path))
            except ValueError:
                # If can't make relative, use absolute
                result_lines.append(str(match))

        result = "\n".join(result_lines) if result_lines else "No matches found"

        return web.json_response({"success": True, "result": result, "is_error": False})

    except Exception as e:
        return web.json_response(
            {"success": False, "result": str(e), "is_error": True}, status=500
        )


async def handle_grep(request: web.Request) -> web.Response:
    """Search for pattern in files.

    Input: {"pattern": str, "path": str?, "include": str?}
    """
    try:
        data = await request.json()
        pattern = data["pattern"]
        search_path = data.get("path")
        include_pattern = data.get("include", "**/*")

        # Determine search directory
        if search_path:
            base_path = Path(search_path)
            if not base_path.is_absolute():
                base_path = request.app["working_dir"] / base_path
        else:
            base_path = request.app["working_dir"]

        # Compile regex pattern
        try:
            regex = re.compile(pattern)
        except re.error as e:
            return web.json_response(
                {
                    "success": False,
                    "result": f"Invalid regex pattern: {e}",
                    "is_error": True,
                }
            )

        # Search files
        matches = []
        for file_path in base_path.glob(include_pattern):
            if not file_path.is_file():
                continue

            try:
                content = file_path.read_text(encoding="utf-8", errors="ignore")
                for line_num, line in enumerate(content.splitlines(), start=1):
                    if regex.search(line):
                        rel_path = file_path.relative_to(base_path)
                        matches.append(f"{rel_path}:{line_num}:{line}")
            except Exception:
                # Skip files that can't be read
                continue

        result = "\n".join(matches) if matches else "No matches found"

        return web.json_response({"success": True, "result": result, "is_error": False})

    except Exception as e:
        return web.json_response(
            {"success": False, "result": str(e), "is_error": True}, status=500
        )
