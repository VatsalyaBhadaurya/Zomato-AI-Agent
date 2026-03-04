import os
import pytest

from zomato_agent import ZomatoMcpAgent


def test_default_url():
    agent = ZomatoMcpAgent()
    assert agent.base_url.endswith("/mcp")


def test_env_override(monkeypatch):
    monkeypatch.setenv("ZOMATO_MCP_URL", "https://example.com/foo")
    monkeypatch.setenv("ZOMATO_MCP_KEY", "secret")
    agent = ZomatoMcpAgent()
    assert agent.base_url == "https://example.com/foo"
    assert agent.api_key == "secret"
    assert agent.session.headers.get("Authorization") == "Bearer secret"
