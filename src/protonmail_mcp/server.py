import logging
import os
import sys

from dotenv import load_dotenv

from mcp.server.fastmcp import FastMCP

from protonmail_mcp.imap_pool import IMAPPool
from protonmail_mcp.tools import emails, folders, move

load_dotenv()

# Log to file since stdout is the MCP stdio transport and stderr can be
# swallowed depending on how the host launches us.
LOG_FILE = os.getenv("PROTONMAIL_MCP_LOG", os.path.join(os.path.dirname(__file__), "..", "..", "mcp.log"))
LOG_LEVEL = os.getenv("PROTONMAIL_MCP_LOG_LEVEL", "DEBUG")

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL.upper(), logging.DEBUG),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.FileHandler(os.path.abspath(LOG_FILE))],
)
log = logging.getLogger("protonmail_mcp")

log.info("Starting protonmail-mcp server")
log.info("Python %s", sys.version)
log.info("Host=%s Port=%s User=%s",
         os.getenv("PROTON_BRIDGE_HOST", "127.0.0.1"),
         os.getenv("PROTON_BRIDGE_IMAP_PORT", "1143"),
         os.getenv("PROTON_BRIDGE_USERNAME", "(not set)"))

mcp = FastMCP("protonmail")

pool = IMAPPool(
    host=os.getenv("PROTON_BRIDGE_HOST", "127.0.0.1"),
    port=int(os.getenv("PROTON_BRIDGE_IMAP_PORT", "1143")),
    username=os.getenv("PROTON_BRIDGE_USERNAME", ""),
    password=os.getenv("PROTON_BRIDGE_PASSWORD", ""),
)

folders.register(mcp, pool)
emails.register(mcp, pool)
move.register(mcp, pool)

log.info("Tools registered: %s", list(mcp._tool_manager._tools.keys()))


def main():
    log.info("Starting stdio transport")
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
