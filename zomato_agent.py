"""Simple Python AI agent for the Zomato MCP server.

This script demonstrates how you can interact with the
Zomato "MCP" (manifest) server described in the
`Zomato/mcp-server-manifest` repository.  The original
manifest repository is just documentation: it tells you how
to point tools such as VS Code or Claude at the hosted
service.  In this workspace we build a tiny command‑line
agent that sends natural language prompts to the server and
prints the response.

The actual MCP protocol is opaque; in practice the server
typically expects a JSON POST containing an `input` field.
Authorization is required (401 seen when hitting the default
URL), so you must supply a bearer token via environment
variable or configure your own local MCP instance.

Usage
-----
1. install dependencies: ``pip install -r requirements.txt``
2. set either ``ZOMATO_MCP_URL`` or ``ZOMATO_MCP_KEY`` in your
   environment (the hosted url is ``https://mcp-server.zomato.com/mcp``).
3. run ``python zomato_agent.py`` and type free‑form prompts.

Example prompts (copied from the manifest README):
- "Show me the best rated restaurants near me"
- "Find pizza places within 3km"
- "Add 2 margherita pizzas from dominoz to my cart"

This code is a skeleton; a production agent would include
better parsing, caching, error handling, and perhaps integrate
an LLM locally to map intent to API calls.
"""

import os
import requests
import json


class ZomatoMcpAgent:
    def __init__(self, base_url=None, api_key=None, timeout=15):
        self.base_url = base_url or os.getenv("ZOMATO_MCP_URL", "https://mcp-server.zomato.com/mcp")
        self.api_key = api_key or os.getenv("ZOMATO_MCP_KEY")
        self.session = requests.Session()
        if self.api_key:
            self.session.headers.update({"Authorization": f"Bearer {self.api_key}"})
        self.timeout = timeout

    def send_prompt(self, prompt: str) -> dict:
        """Send a free-text prompt to the MCP server and return the JSON response."""
        payload = {"input": prompt}
        resp = self.session.post(self.base_url, json=payload, timeout=self.timeout)
        resp.raise_for_status()
        try:
            return resp.json()
        except ValueError:
            # server didn't return JSON; wrap raw text
            return {"output": resp.text}


def main():
    print("Zomato MCP CLI agent")
    agent = ZomatoMcpAgent()

    while True:
        try:
            prompt = input("You> ")
        except (EOFError, KeyboardInterrupt):
            print("\nbye")
            break
        if not prompt or prompt.lower() in ("quit", "exit"):
            break
        try:
            result = agent.send_prompt(prompt)
            # the real server may use a field other than 'output'
            output = result.get("output") or result.get("response") or result
            print("Agent>", json.dumps(output, indent=2) if isinstance(output, (dict, list)) else output)
        except Exception as e:
            print("Error:", e)


if __name__ == "__main__":
    main()
