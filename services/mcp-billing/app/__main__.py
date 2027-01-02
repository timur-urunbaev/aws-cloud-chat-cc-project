"""Runs the servers: python -m app"""

from mcp_common import serve

from app.server import SERVERS

if __name__ == "__main__":
    serve(SERVERS)
