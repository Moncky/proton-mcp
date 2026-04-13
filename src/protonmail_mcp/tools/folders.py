import asyncio

from mcp.server.fastmcp import FastMCP

from protonmail_mcp.imap_pool import IMAPPool


def register(mcp: FastMCP, pool: IMAPPool):

    @mcp.tool()
    async def list_folders() -> list[dict]:
        """List all IMAP folders with their flags and delimiter."""
        async with pool.connection() as client:
            raw = await asyncio.to_thread(client.list_folders)
        results = []
        for flags, delimiter, name in raw:
            results.append({
                "name": name,
                "flags": [str(f) for f in flags],
                "delimiter": delimiter,
            })
        return results

    @mcp.tool()
    async def create_folder(name: str) -> str:
        """Create a new IMAP folder. No-op if it already exists.

        Args:
            name: The folder name to create.
        """
        async with pool.connection() as client:
            existing = await asyncio.to_thread(client.list_folders)
            existing_names = {f[2] for f in existing}
            if name in existing_names:
                return f"Folder '{name}' already exists."
            await asyncio.to_thread(client.create_folder, name)
        return f"Folder '{name}' created."
