"""Async MCP Streamable HTTP client bridge for Gemini function calling."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

import httpx2
from google.genai import types
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.core.config import settings

TOOL_STATUS_LABELS: dict[str, str] = {
    "search_restaurants": "Searching restaurants...",
    "get_menu": "Retrieving menu...",
    "add_to_cart": "Adding item to cart...",
    "view_cart": "Checking your cart...",
    "preview_order": "Preparing order preview...",
    "place_order": "Placing your order...",
    "track_order": "Checking order status...",
    "cancel_order": "Cancelling order...",
}


def _clean_schema_for_gemini(node: Any) -> dict[str, Any]:
    """Convert JSON Schema from MCP into a Gemini-compatible parameter schema."""
    if not isinstance(node, dict):
        return {"type": "STRING"}

    # Handle Pydantic anyOf nullable types like [{"type": "string"}, {"type": "null"}]
    if "anyOf" in node and isinstance(node["anyOf"], list):
        non_null = [
            opt for opt in node["anyOf"] if isinstance(opt, dict) and opt.get("type") != "null"
        ]
        chosen = _clean_schema_for_gemini(non_null[0]) if non_null else {"type": "STRING"}
        if "description" in node and "description" not in chosen:
            chosen["description"] = node["description"]
        return chosen

    raw_type = str(node.get("type", "object")).upper()
    type_map = {
        "OBJECT": "OBJECT",
        "STRING": "STRING",
        "INTEGER": "INTEGER",
        "NUMBER": "NUMBER",
        "BOOLEAN": "BOOLEAN",
        "ARRAY": "ARRAY",
    }
    cleaned: dict[str, Any] = {"type": type_map.get(raw_type, "STRING")}

    if "description" in node and isinstance(node["description"], str):
        cleaned["description"] = node["description"]

    if cleaned["type"] == "OBJECT":
        props = node.get("properties")
        if isinstance(props, dict):
            cleaned["properties"] = {
                k: _clean_schema_for_gemini(v) for k, v in props.items()
            }
        required = node.get("required")
        if isinstance(required, list) and required:
            cleaned["required"] = [str(r) for r in required]
    elif cleaned["type"] == "ARRAY":
        items = node.get("items")
        cleaned["items"] = _clean_schema_for_gemini(items) if isinstance(items, dict) else {"type": "STRING"}

    return cleaned


class MCPToolBridge:
    """Connects the FastAPI backend to the Twiggy Genie Streamable HTTP MCP server."""

    def __init__(
        self,
        bearer_token: str,
        mcp_url: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        self._bearer_token = bearer_token
        self.mcp_url = mcp_url or settings.mcp_server_url
        self.timeout = timeout

    @asynccontextmanager
    async def _session(self) -> AsyncIterator[ClientSession]:
        async with httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {self._bearer_token}"},
            timeout=self.timeout,
        ) as http_client:
            async with streamable_http_client(
                self.mcp_url,
                http_client=http_client,
            ) as (read_stream, write_stream, _):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    yield session

    async def list_gemini_declarations(self) -> list[types.FunctionDeclaration]:
        """Discover MCP tools and convert them to Gemini FunctionDeclarations."""
        async with self._session() as session:
            result = await session.list_tools()

        declarations: list[types.FunctionDeclaration] = []
        for tool in result.tools:
            schema = _clean_schema_for_gemini(tool.inputSchema)
            declarations.append(
                types.FunctionDeclaration(
                    name=tool.name,
                    description=tool.description or "",
                    parameters_json_schema=schema,
                )
            )
        return declarations

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Execute a tool on the Streamable HTTP MCP server and return parsed JSON."""
        try:
            async with self._session() as session:
                result = await session.call_tool(name, arguments or {})
        except Exception:
            return {
                "ok": False,
                "error": {
                    "code": "MCP_UNAVAILABLE",
                    "message": "The MCP ordering service is temporarily unavailable.",
                },
            }

        if result.structuredContent is not None and isinstance(result.structuredContent, dict):
            return result.structuredContent

        for block in result.content:
            text = getattr(block, "text", None)
            if isinstance(text, str):
                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    return {"ok": not result.isError, "message": text}

        return {
            "ok": not result.isError,
            "error": {"code": "EMPTY_TOOL_RESPONSE", "message": "No structured response from MCP tool."},
        }
