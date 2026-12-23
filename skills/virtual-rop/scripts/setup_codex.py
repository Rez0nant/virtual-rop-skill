"""Register a read-only MCP connection in Codex and start interactive OAuth."""
import argparse
import json
import shutil
import subprocess
import sys
from urllib.parse import urlparse


def main():
    parser = argparse.ArgumentParser(description="One-time connection setup for Codex")
    parser.add_argument("--url", required=True, help="HTTPS URL supplied by the administrator")
    parser.add_argument("--client-id", required=True, help="Public OAuth client ID")
    parser.add_argument("--name", default="virtual-rop", help="Codex MCP connection name")
    args = parser.parse_args()
    url = urlparse(args.url)
    if (url.scheme != "https" or not url.hostname or url.username or url.password
            or url.query or url.fragment or not url.path.endswith("/mcp")):
        parser.error("The server address must be an HTTPS MCP URL without credentials or query parameters")
    if not args.client_id.strip() or args.client_id.startswith("-") or not args.name.replace("-", "").replace("_", "").isalnum():
        parser.error("Invalid client ID or connection name")
    codex = shutil.which("codex")
    if not codex:
        parser.error("Codex CLI was not found; install it and sign in first")
    result = subprocess.run([codex, "mcp", "list", "--json"], capture_output=True, text=True, check=True)
    configured = json.loads(result.stdout)
    if not isinstance(configured, list):
        raise RuntimeError("Cannot verify existing connections")
    if any(item.get("name") == args.name for item in configured if isinstance(item, dict)):
        print("The connection already exists. Review it before changing settings; nothing was overwritten.", file=sys.stderr)
        return 2
    subprocess.run([codex, "mcp", "add", args.name, "--url", args.url,
                    "--oauth-client-id", args.client_id, "--oauth-resource", args.url], check=True)
    print("Complete sign-in in your browser. Do not paste passwords or tokens into chat.", flush=True)
    subprocess.run([codex, "mcp", "login", args.name, "--scopes", "openlines:read"], check=True)
    print("Connection authorized. Restart Codex and ask to analyze a permitted chat.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
