"""Enhanced Python AI agent for the Zomato MCP server with OAuth support.

This script demonstrates how you can interact with the Zomato MCP server.
The server uses OAuth for authentication, requiring:
1. Fetching OAuth metadata from .well-known/oauth-authorization-server
2. Obtaining an access token (via OAuth or client credentials)
3. Sending MCP initialize request with proper authentication
4. Handling natural-language prompts with bearer token

The MCP protocol expects:
- POST requests with JSON bodies
- Bearer token in Authorization header
- Proper initialization handshake

Usage
-----
1. Install dependencies: ``pip install -r requirements.txt``
2. Set credentials:
   - Option A: Environment variables ZOMATO_MCP_URL, ZOMATO_MCP_KEY, ZOMATO_CLIENT_ID, ZOMATO_CLIENT_SECRET
   - Option B: Use interactive `setkey <token>` command at runtime
   - Option C: Store in ~/.zomato_agent_config.json
3. Run ``python zomato_agent.py`` and type free-form prompts.

Example prompts:
- "Show me the best rated restaurants near me"
- "Find pizza places within 3km"
- "Add 2 margherita pizzas from dominoz to my cart"
"""

import os
import requests
import json
import time
from typing import Optional, Dict, Any
from urllib.parse import urljoin


class ZomatoMcpAgent:
    CONFIG_FILE = os.path.expanduser("~/.zomato_agent_config.json")
    OAUTH_TIMEOUT = 10

    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        timeout: int = 15,
    ):
        self.base_url = base_url or os.getenv(
            "ZOMATO_MCP_URL", "https://mcp-server.zomato.com/mcp"
        )
        # Prefer explicit args, then env vars, then config file
        config = self._load_config_file()
        self.api_key = api_key or os.getenv("ZOMATO_MCP_KEY") or config.get("api_key")
        self.client_id = client_id or os.getenv("ZOMATO_CLIENT_ID") or config.get("client_id")
        self.client_secret = (
            client_secret or os.getenv("ZOMATO_CLIENT_SECRET") or config.get("client_secret")
        )
        self.timeout = timeout
        self.session = requests.Session()
        self._oauth_metadata = None
        self._token_expires_at = 0

        # Initial setup: try to load or refresh token
        if self.api_key:
            self.session.headers.update({"Authorization": f"Bearer {self.api_key}"})

    def _load_config_file(self) -> Dict[str, Any]:
        try:
            with open(self.CONFIG_FILE, "r") as f:
                return json.load(f)
        except (IOError, ValueError):
            return {}

    def save_credentials(
        self,
        api_key: Optional[str] = None,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
    ):
        """Persist credentials to the config file."""
        config = self._load_config_file()
        if api_key:
            config["api_key"] = api_key
            self.api_key = api_key
            self.session.headers.update({"Authorization": f"Bearer {api_key}"})
        if client_id:
            config["client_id"] = client_id
            self.client_id = client_id
        if client_secret:
            config["client_secret"] = client_secret
            self.client_secret = client_secret

        os.makedirs(os.path.dirname(self.CONFIG_FILE), exist_ok=True)
        with open(self.CONFIG_FILE, "w") as f:
            json.dump(config, f, indent=2)

    def get_oauth_metadata(self) -> Dict[str, Any]:
        """Fetch OAuth authorization server metadata."""
        if self._oauth_metadata:
            return self._oauth_metadata

        oauth_url = urljoin(self.base_url.rsplit("/", 1)[0], "/.well-known/oauth-authorization-server")
        try:
            resp = self.session.get(oauth_url, timeout=self.OAUTH_TIMEOUT)
            resp.raise_for_status()
            self._oauth_metadata = resp.json()
            return self._oauth_metadata
        except Exception as e:
            print(f"Warning: Could not fetch OAuth metadata from {oauth_url}: {e}")
            return {}

    def get_access_token_oauth(self) -> Optional[str]:
        """
        Obtain access token using OAuth client credentials flow.
        Requires client_id and client_secret to be set.
        """
        if not self.client_id or not self.client_secret:
            return None

        metadata = self.get_oauth_metadata()
        token_endpoint = metadata.get("token_endpoint")
        if not token_endpoint:
            print("Error: No token_endpoint in OAuth metadata")
            return None

        try:
            resp = self.session.post(
                token_endpoint,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                },
                timeout=self.OAUTH_TIMEOUT,
            )
            resp.raise_for_status()
            data = resp.json()
            token = data.get("access_token")
            expires_in = data.get("expires_in", 3600)
            self._token_expires_at = time.time() + expires_in
            if token:
                self.session.headers.update({"Authorization": f"Bearer {token}"})
                self.api_key = token
            return token
        except Exception as e:
            print(f"Error obtaining OAuth token: {e}")
            return None

    def initialize(self) -> bool:
        """Send MCP initialize request to establish the connection."""
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "zomato-agent", "version": "0.0.1"},
            },
        }
        try:
            resp = self.session.post(self.base_url, json=payload, timeout=self.timeout)
            resp.raise_for_status()
            result = resp.json()
            if "error" in result:
                print(f"Initialize error: {result['error']}")
                return False
            print(f"MCP initialized: {result.get('result', {}).get('serverInfo', {}).get('name', 'Zomato MCP')}")
            return True
        except Exception as e:
            print(f"Initialize failed: {e}")
            return False

    def send_prompt(self, prompt: str) -> Dict[str, Any]:
        """Send a natural-language prompt to the MCP server."""
        payload = {
            "jsonrpc": "2.0",
            "id": int(time.time() * 1000) % 1000000,
            "method": "call_tool",
            "params": {
                "name": "process_query",
                "arguments": {
                    "query": prompt,
                },
            },
        }
        try:
            resp = self.session.post(self.base_url, json=payload, timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            # Fallback to simple POST for compatibility
            fallback_payload = {"input": prompt}
            try:
                resp = self.session.post(self.base_url, json=fallback_payload, timeout=self.timeout)
                resp.raise_for_status()
                return resp.json()
            except Exception as e2:
                print(f"Error sending prompt: {e2}")
                return {"error": str(e2)}



def main():
    print("="*60)
    print("Zomato MCP Agent (with OAuth support)")
    print("="*60)

    agent = ZomatoMcpAgent()

    if not agent.api_key and not (agent.client_id and agent.client_secret):
        print(
            "\nNo credentials configured. Options:\n"
            "  1. Use 'setkey <token>' to set an API key\n"
            "  2. Use 'oauth <client_id> <client_secret>' to set OAuth credentials\n"
            "  3. Set environment: ZOMATO_MCP_KEY or ZOMATO_CLIENT_ID/ZOMATO_CLIENT_SECRET\n"
        )

    print("\nType 'help' for commands, 'quit' to exit.\n")

    while True:
        try:
            prompt = input("You> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not prompt or prompt.lower() in ("quit", "exit"):
            break

        parts = prompt.split(None, 1)
        cmd = parts[0].lower()

        # Handle configuration commands
        if cmd == "help":
            print(
                "\nCommands:\n"
                "  setkey <token>                 - Set API key\n"
                "  oauth <id> <secret>            - Set OAuth credentials\n"
                "  init                           - Initialize MCP connection\n"
                "  status                         - Show connection status\n"
                "  Any other text is sent as a prompt to the server.\n"
            )
            continue

        if cmd == "setkey":
            if len(parts) == 2:
                key = parts[1].strip()
                agent.save_credentials(api_key=key)
                print(f"✓ API key saved (length: {len(key)})")
            else:
                print("Usage: setkey <your-api-key>")
            continue

        if cmd == "oauth":
            tokens = prompt.split()
            if len(tokens) == 3:
                client_id = tokens[1]
                client_secret = tokens[2]
                agent.save_credentials(client_id=client_id, client_secret=client_secret)
                print(f"✓ OAuth credentials saved (client_id: {client_id})")
            else:
                print("Usage: oauth <client_id> <client_secret>")
            continue

        if cmd == "init":
            success = agent.initialize()
            if success:
                print("✓ MCP connection initialized")
            else:
                print("✗ Failed to initialize MCP connection")
            continue

        if cmd == "status":
            print("\nConnection Status:")
            print(f"  Base URL: {agent.base_url}")
            print(f"  API Key: {'Set' if agent.api_key else 'Not set'}")
            print(f"  OAuth Client ID: {'Set' if agent.client_id else 'Not set'}")
            print(f"  Auth Header: {agent.session.headers.get('Authorization', 'Not set')[:20]}...")
            continue

        # Regular prompt: require auth before sending
        if not agent.api_key:
            # Try OAuth token if credentials are available
            if agent.client_id and agent.client_secret:
                print("Attempting OAuth token fetch...")
                token = agent.get_access_token_oauth()
                if not token:
                    print("Failed to obtain OAuth token. Use 'setkey' or 'oauth' to configure.")
                    continue
            else:
                print("No credentials configured. Use 'setkey' or 'oauth' command first.")
                continue

        try:
            result = agent.send_prompt(prompt)
            # Extract and display response
            if "result" in result:
                output = result["result"].get("content", [{}])[0].get("text", str(result["result"]))
            elif "output" in result:
                output = result["output"]
            elif "error" in result:
                output = f"Error: {result['error']}"
            else:
                output = result

            if isinstance(output, (dict, list)):
                print("Agent>", json.dumps(output, indent=2))
            else:
                print("Agent>", output)
        except Exception as e:
            print(f"Error: {e}")


if __name__ == "__main__":
    main()
