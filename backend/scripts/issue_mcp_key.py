"""Issue one database-backed MCP key to an existing Google-authenticated user."""

from __future__ import annotations

import argparse
import sys

from pymongo.errors import PyMongoError

from app.config import get_settings
from app.db import get_database
from app.security.mcp_keys import get_mcp_pepper, issue_mcp_key


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email", help="email of an existing allow-listed Google-authenticated user")
    parser.add_argument("--label", default=None, help="optional descriptive key label")
    args = parser.parse_args()

    settings = get_settings()
    try:
        pepper = get_mcp_pepper(settings)
        database = get_database(settings)
        issued = issue_mcp_key(
            args.email,
            args.label,
            database["users"],
            database["mcp_credentials"],
            pepper=pepper,
            allowed_emails=settings.allowed_emails_list,
        )
    except ValueError as exc:
        print(f"MCP key issuance refused: {exc}", file=sys.stderr)
        return 2
    except (PyMongoError, RuntimeError):
        # Driver errors can contain connection strings; keep diagnostic output secret-safe.
        print("MCP key issuance failed; verify MCP_KEY_PEPPER and MongoDB configuration/connectivity.", file=sys.stderr)
        return 1

    # This is the only output of the plaintext credential. Never log or persist it.
    print(issued.plaintext_key)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
