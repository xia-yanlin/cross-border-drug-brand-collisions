"""MCP JSON-RPC 2.0 over UTF-8, line-delimited stdio."""
import argparse
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

if __package__:
    from ..country_normalization import CountryResolutionError
    from ..drug_identity_guard import DrugIdentityGuard
    from .tool_definitions import TOOLS
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from country_normalization import CountryResolutionError
    from drug_identity_guard import DrugIdentityGuard
    from tool_definitions import TOOLS

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
TOOL_MAP = {t["name"]: t for t in TOOLS}


def reject_constant(value):
    raise ValueError("Invalid JSON numeric constant")


def serve(stdin, stdout, guard):
    phase = "new"

    def send(value):
        stdout.write(json.dumps({"jsonrpc": "2.0", **value}, ensure_ascii=True, allow_nan=False) + "\n")
        stdout.flush()

    def error(request_id, code, message):
        send({"id": request_id, "error": {"code": code, "message": message}})

    for line in stdin:
        try:
            request = json.loads(line, parse_constant=reject_constant)
        except (ValueError, RecursionError):
            error(None, -32700, "Parse error")
            continue
        if (not isinstance(request, dict) or request.get("jsonrpc") != "2.0"
                or not isinstance(request.get("method"), str)
                or ("id" in request and type(request["id"]) not in (int, str))):
            error(None, -32600, "Invalid Request")
            continue
        method, params = request["method"], request.get("params", {})
        if "id" not in request:
            if method == "notifications/initialized" and phase == "negotiated":
                phase = "ready"
            continue
        rid = request["id"]
        if not isinstance(params, dict):
            error(rid, -32602, "Invalid params")
            continue
        if method == "initialize":
            version, client = params.get("protocolVersion"), params.get("clientInfo")
            if (phase != "new" or not isinstance(version, str)
                    or not isinstance(params.get("capabilities"), dict) or not isinstance(client, dict)
                    or not all(isinstance(client.get(k), str) for k in ("name", "version"))):
                error(rid, -32602, "Invalid initialization")
                continue
            phase = "negotiated"
            result = {"protocolVersion": version if version in VERSIONS else VERSIONS[0],
                      "capabilities": {"tools": {}},
                      "serverInfo": {"name": "drug-identity-verifier", "version": "1.0.0"}}
        elif method == "ping":
            result = {}
        elif phase != "ready":
            error(rid, -32002, "Server not initialized")
            continue
        elif method == "tools/list":
            if "cursor" in params:
                error(rid, -32602, "Invalid cursor")
                continue
            result = {"tools": TOOLS}
        elif method == "tools/call":
            name, args = params.get("name"), params.get("arguments", {})
            tool = TOOL_MAP.get(name) if isinstance(name, str) else None
            if tool is None or not isinstance(args, dict):
                error(rid, -32602, "Unknown tool or invalid arguments")
                continue
            schema = tool["inputSchema"]
            try:
                if set(args) - schema["properties"].keys() or set(schema.get("required", [])) - args.keys():
                    raise ValueError("Arguments do not match the tool contract")
                payload = getattr(guard, name)(**args)
            except CountryResolutionError as exc:
                result = {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
            except (ValueError, RuntimeError) as exc:
                result = {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
            else:
                result = {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]}
        else:
            error(rid, -32601, "Method not found")
            continue
        send({"id": rid, "result": result})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verifier-db-path", "--db", type=Path)
    args = parser.parse_args()
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    serve(sys.stdin, sys.stdout, DrugIdentityGuard(args.verifier_db_path))


if __name__ == "__main__":
    main()
