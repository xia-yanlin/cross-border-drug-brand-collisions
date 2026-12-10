"""Canonical tool contracts and projections to host-specific formats."""
from pathlib import Path
import json

BRAND_COUNTRY = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "brand": {"type": "string", "description": "Full medicine brand as printed, including suffixes."},
        "country": {"type": ["string", "null"],
                    "description": "Country of the physical pack as ISO-2, ISO-3 or a country name. Use null if unknown."},
    },
    "required": ["brand"],
}
TOOLS = [
    {"name": "verify_drug_identity", "inputSchema": BRAND_COUNTRY,
     "description": "Gate any brand-based medicine advice. Follow the action and clarifying questions. "
                    "ALLOW_LOCAL_IDENTITY_ONLY permits reporting the verified local UNII set only."},
    {"name": "check_cross_market_collisions", "inputSchema": BRAND_COUNTRY,
     "description": "Find cross-border brand collision records by brand and optional market. "
                    "Read the scope and QC status for each record."},
    {"name": "list_supported_markets",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
     "description": "List ISO country codes in the locally mounted drug registry."},
]


def vendor_schemas():
    common = [{k: tool[k] for k in ("name", "description")} for tool in TOOLS]
    responses, chat, anthropic, gemini, bedrock = [], [], [], [], []
    for base, tool in zip(common, TOOLS, strict=True):
        schema = tool["inputSchema"]
        strict_schema = {**schema, "required": list(schema["properties"])}
        function = {**base, "parameters": strict_schema, "strict": True}
        responses.append({"type": "function", **function})
        chat.append({"type": "function", "function": function})
        anthropic.append({**base, "input_schema": schema})
        gemini.append({**base, "parametersJsonSchema": schema})
        bedrock.append({"toolSpec": {**base, "inputSchema": {"json": schema}}})
    return {"openai_tool_schema.json": responses, "openai_chat_tool_schema.json": chat,
            "anthropic_tool_schema.json": anthropic,
            "gemini_tool_schema.json": [{"functionDeclarations": gemini}],
            "bedrock_tool_schema.json": {"tools": bedrock}}


if __name__ == "__main__":
    for name, content in vendor_schemas().items():
        Path(__file__).with_name(name).write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")
