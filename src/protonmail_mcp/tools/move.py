import asyncio

from mcp.server.fastmcp import FastMCP

from protonmail_mcp.imap_pool import IMAPPool

PROTECTED_TARGETS = {"trash", "deleted", "deleted items", "bin", "delete"}


def safe_target(target: str) -> str:
    """Redirect delete-like targets to SuggestedDelete."""
    if target.lower().strip() in PROTECTED_TARGETS:
        return "SuggestedDelete"
    return target


async def _ensure_folder(pool: IMAPPool, name: str):
    async with pool.connection() as client:
        existing = await asyncio.to_thread(client.list_folders)
        existing_names = {f[2] for f in existing}
        if name not in existing_names:
            await asyncio.to_thread(client.create_folder, name)


async def _move_uids(client, uids: list[int], target: str):
    """Move UIDs using MOVE if supported, else COPY+DELETE fallback."""
    try:
        await asyncio.to_thread(client.move, uids, target)
    except Exception:
        await asyncio.to_thread(client.copy, uids, target)
        await asyncio.to_thread(client.add_flags, uids, [b"\\Deleted"])
        await asyncio.to_thread(client.expunge, uids)


def register(mcp: FastMCP, pool: IMAPPool):

    @mcp.tool()
    async def move_emails(
        uids: list[int],
        target: str,
        folder: str = "INBOX",
    ) -> dict:
        """Move emails by UID to a target folder.

        Delete protection: if target looks like a trash folder, emails go to
        'SuggestedDelete' instead so a human can review.

        Args:
            uids: List of email UIDs to move.
            target: Destination folder name.
            folder: Source folder (default: INBOX).
        """
        actual_target = safe_target(target)
        redirected = actual_target != target

        if redirected:
            await _ensure_folder(pool, "SuggestedDelete")

        await _ensure_folder(pool, actual_target)

        async with pool.connection() as client:
            await asyncio.to_thread(client.select_folder, folder)
            await _move_uids(client, uids, actual_target)

        result = {
            "moved": len(uids),
            "source": folder,
            "target": actual_target,
        }
        if redirected:
            result["note"] = (
                f"Delete protection: target '{target}' was redirected to "
                f"'SuggestedDelete'. A human should review before permanent deletion."
            )
        return result

    @mcp.tool()
    async def bulk_move_emails(
        target: str,
        folder: str = "INBOX",
        sender: str | None = None,
        subject: str | None = None,
        since: str | None = None,
        before: str | None = None,
        unread: bool | None = None,
        max_emails: int = 500,
    ) -> dict:
        """Move emails matching search criteria to a target folder.

        Delete protection: trash-like targets redirect to 'SuggestedDelete'.
        Processes in batches of 100. Safety limit of max_emails (default 500).

        Args:
            target: Destination folder name.
            folder: Source folder to search (default: INBOX).
            sender: Filter by sender.
            subject: Filter by subject.
            since: Emails on or after date (DD-Mon-YYYY).
            before: Emails before date (DD-Mon-YYYY).
            unread: If true, only unseen; if false, only seen.
            max_emails: Safety limit on total emails to move (default: 500).
        """
        actual_target = safe_target(target)
        redirected = actual_target != target

        criteria: list = []
        if sender:
            criteria.extend(["FROM", sender])
        if subject:
            criteria.extend(["SUBJECT", subject])
        if since:
            criteria.extend(["SINCE", since])
        if before:
            criteria.extend(["BEFORE", before])
        if unread is True:
            criteria.append("UNSEEN")
        elif unread is False:
            criteria.append("SEEN")

        if not criteria:
            return {"error": "At least one search criterion is required for bulk move."}

        if redirected:
            await _ensure_folder(pool, "SuggestedDelete")
        await _ensure_folder(pool, actual_target)

        async with pool.connection() as client:
            await asyncio.to_thread(client.select_folder, folder)
            uids = await asyncio.to_thread(client.search, criteria)

        total_matched = len(uids)
        uids = uids[:max_emails]

        moved = 0
        batch_size = 100
        for i in range(0, len(uids), batch_size):
            batch = uids[i : i + batch_size]
            async with pool.connection() as client:
                await asyncio.to_thread(client.select_folder, folder)
                await _move_uids(client, batch, actual_target)
            moved += len(batch)

        result = {
            "matched": total_matched,
            "moved": moved,
            "source": folder,
            "target": actual_target,
        }
        if total_matched > max_emails:
            result["truncated"] = True
            result["note_limit"] = (
                f"Only moved {max_emails} of {total_matched} matches. "
                f"Run again or increase max_emails."
            )
        if redirected:
            result["note_delete_protection"] = (
                f"Target '{target}' was redirected to 'SuggestedDelete'. "
                f"A human should review before permanent deletion."
            )
        return result
