"""Runs the server: python -m app"""

from mcp_common import serve

from app.server import server

if __name__ == "__main__":
    serve({"yandex-go": server})
