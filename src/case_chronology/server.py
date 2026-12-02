"""FastMCP registration only. No business logic belongs here."""

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("case-chronology")


def main() -> None:
    """Run over stdio. stdout is the protocol channel: never print() anywhere."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
