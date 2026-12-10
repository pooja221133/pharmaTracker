#!/usr/bin/env python3
"""
PostToolUse governance hook.
Logs file-edit events to .claude/audit_hook.log.
Payload logged:  timestamp, tool, file_path
Payload excluded: file contents, old_string, new_string, descriptions.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

LOG_PATH = Path(__file__).parent.parent / "audit_hook.log"

# Fields whose values must never appear in the hook log
_EXCLUDED = frozenset({
    "content", "new_string", "old_string",
    "file_contents", "description", "text",
})


def main() -> None:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except (json.JSONDecodeError, ValueError):
        sys.exit(0)

    tool_name = payload.get("tool_name", payload.get("tool", "unknown"))
    tool_input = payload.get("tool_input", payload.get("input", {}))

    file_path = ""
    if isinstance(tool_input, dict):
        file_path = tool_input.get("file_path", tool_input.get("path", ""))

    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "tool": tool_name,
        "file_path": str(file_path),
    }

    try:
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass  # never block the agent

    sys.exit(0)


if __name__ == "__main__":
    main()
