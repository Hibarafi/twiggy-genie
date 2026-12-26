"""Configuration for the Twiggy Genie MCP Server (loaded from environment)."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

MCP_SERVER_DIR = Path(__file__).resolve().parents[1]


class MCPSettings(BaseSettings):
    """Runtime settings for the Streamable HTTP MCP server."""

    commerce_api_base_url: str = "http://localhost:8000/api"
    mcp_host: str = "127.0.0.1"
    mcp_port: int = 8001
    mcp_path: str = "/mcp"
    request_timeout_seconds: float = 15.0
    high_value_order_threshold: float = 2000.0

    model_config = SettingsConfigDict(
        env_file=str(MCP_SERVER_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


mcp_settings = MCPSettings()
