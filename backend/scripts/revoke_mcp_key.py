"""Immediately revoke an MCP credential by its public key ID."""

from __future__ import annotations

import argparse
import sys

from pymongo.errors import PyMongoError

from app.config import get_settings
from app.db import get_database
from app.security.mcp_keys import revoke_mcp_key


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key_id", help="public key ID from the credential label/record")
    args = parser.parse_args()
    try:
        database = get_database(get_settings())
        revoked = revoke_mcp_key(database["mcp_credentials"], args.key_id)
    except ValueError as exc:
        print(f"MCP key revocation refused: {exc}", file=sys.stderr)
        return 2
    except (PyMongoError, RuntimeError):
        print("MCP key revocation failed; verify MongoDB configuration/connectivity.", file=sys.stderr)
        return 1
    print("revoked" if revoked else "not found or already revoked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
