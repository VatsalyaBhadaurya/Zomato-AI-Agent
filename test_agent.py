import os
import json
import pytest
from unittest.mock import patch, MagicMock
from zomato_agent import ZomatoMcpAgent


def test_default_url():
    agent = ZomatoMcpAgent()
    assert agent.base_url.endswith("/mcp")


def test_env_override(monkeypatch):
    monkeypatch.setenv("ZOMATO_MCP_URL", "https://example.com/foo")
    monkeypatch.setenv("ZOMATO_MCP_KEY", "test_key_123")
    agent = ZomatoMcpAgent()
    assert agent.base_url == "https://example.com/foo"
    assert agent.api_key == "test_key_123"
    assert agent.session.headers.get("Authorization") == "Bearer test_key_123"


def test_config_file_storage(monkeypatch, tmp_path):
    """Test saving and loading credentials from config file."""
    config_file = tmp_path / ".zomato_agent_config.json"
    monkeypatch.setenv("HOME", str(tmp_path))
    
    agent = ZomatoMcpAgent()
    assert agent.api_key is None
    
    # Save API key
    agent.save_credentials(api_key="mykey")
    
    # Verify file was created
    assert config_file.exists()
    data = json.loads(config_file.read_text())
    assert data["api_key"] == "mykey"
    assert agent.session.headers.get("Authorization") == "Bearer mykey"


def test_oauth_credentials(monkeypatch, tmp_path):
    """Test storing OAuth client credentials."""
    monkeypatch.setenv("HOME", str(tmp_path))
    
    agent = ZomatoMcpAgent()
    agent.save_credentials(client_id="client123", client_secret="secret456")
    
    # New instance should load from config
    agent2 = ZomatoMcpAgent()
    assert agent2.client_id == "client123"
    assert agent2.client_secret == "secret456"


def test_oauth_metadata_fetch(monkeypatch):
    """Test fetching OAuth metadata from well-known endpoint."""
    mock_metadata = {
        "token_endpoint": "https://oauth.example.com/token",
        "authorization_endpoint": "https://oauth.example.com/authorize",
    }
    
    with patch.object(ZomatoMcpAgent, 'session') as mock_session:
        agent = ZomatoMcpAgent()
        mock_response = MagicMock()
        mock_response.json.return_value = mock_metadata
        agent.session.get = MagicMock(return_value=mock_response)
        
        metadata = agent.get_oauth_metadata()
        assert metadata.get("token_endpoint") == "https://oauth.example.com/token"


def test_initialize_mcp(monkeypatch):
    """Test MCP initialize handshake."""
    agent = ZomatoMcpAgent(api_key="test_token")
    
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {
            "serverInfo": {"name": "Zomato MCP", "version": "1.0"},
            "capabilities": {},
        },
    }
    mock_response.raise_for_status = MagicMock()
    
    with patch.object(agent.session, "post", return_value=mock_response) as mock_post:
        result = agent.initialize()
        assert result is True
        # Verify initialize was called with correct payload
        call_args = mock_post.call_args
        assert call_args[1]["json"]["method"] == "initialize"

