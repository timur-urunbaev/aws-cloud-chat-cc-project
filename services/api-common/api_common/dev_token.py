"""Prints a token for AUTH_MODE=dev: python -m api_common.dev_token alice [--admin]"""

import sys
import time

import jwt

from api_common.auth import ADMIN_GROUP, DEV_KEY


def dev_token(name: str, *, admin: bool = False, ttl: int = 24 * 3600) -> str:
    claims = {"sub": f"dev-{name}", "exp": int(time.time()) + ttl, "cognito:groups": [ADMIN_GROUP] * admin}
    return jwt.encode(claims, DEV_KEY, algorithm="HS256")


if __name__ == "__main__":
    names = [arg for arg in sys.argv[1:] if not arg.startswith("-")]
    print(dev_token(names[0] if names else "alice", admin="--admin" in sys.argv))  # noqa: T201
