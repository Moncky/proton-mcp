import asyncio
import email
import email.policy
from email.header import decode_header, make_header

from mcp.server.fastmcp import FastMCP

from protonmail_mcp.imap_pool import IMAPPool


def _decode_header_value(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return str(value)


def _parse_address(addr) -> str:
    if addr is None:
        return ""
    if isinstance(addr, str):
        return addr
    # imapclient Envelope address tuple: (name, route, mailbox, host)
    name, _, mailbox, host = addr
    if mailbox is None or host is None:
        return _decode_header_value(name) if name else ""
    email_addr = f"{mailbox.decode('utf-8', errors='replace')}@{host.decode('utf-8', errors='replace')}"
    if name:
        decoded_name = name.decode("utf-8", errors="replace") if isinstance(name, bytes) else name
        return f"{decoded_name} <{email_addr}>"
    return email_addr


def _parse_addresses(addrs) -> list[str]:
    if not addrs:
        return []
    return [_parse_address(a) for a in addrs]


def _format_envelope(uid: int, envelope, flags) -> dict:
    return {
        "uid": uid,
        "subject": _decode_header_value(envelope.subject),
        "from": _parse_addresses(envelope.from_),
        "to": _parse_addresses(envelope.to),
        "date": str(envelope.date) if envelope.date else None,
        "flags": [str(f) for f in flags],
    }


def register(mcp: FastMCP, pool: IMAPPool):

    @mcp.tool()
    async def list_emails(
        folder: str = "INBOX",
        offset: int = 0,
        limit: int = 50,
    ) -> dict:
        """List emails in a folder with pagination, newest first.

        Args:
            folder: IMAP folder name (default: INBOX).
            offset: Number of emails to skip from the newest (default: 0).
            limit: Maximum number of emails to return (default: 50).
        """
        async with pool.connection() as client:
            await asyncio.to_thread(client.select_folder, folder, readonly=True)

            uids = await asyncio.to_thread(client.search, ["ALL"])
            total = len(uids)

            # Newest first
            uids = list(reversed(uids))
            page = uids[offset : offset + limit]

            if not page:
                return {"total": total, "offset": offset, "emails": []}

            raw = await asyncio.to_thread(
                client.fetch, page, ["ENVELOPE", "FLAGS"]
            )

        emails = []
        for uid in page:
            if uid not in raw:
                continue
            data = raw[uid]
            envelope = data.get(b"ENVELOPE")
            flags = data.get(b"FLAGS", ())
            if envelope:
                emails.append(_format_envelope(uid, envelope, flags))

        return {"total": total, "offset": offset, "emails": emails}

    @mcp.tool()
    async def search_emails(
        folder: str = "INBOX",
        sender: str | None = None,
        subject: str | None = None,
        since: str | None = None,
        before: str | None = None,
        unread: bool | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> dict:
        """Search emails by criteria within a folder.

        Args:
            folder: IMAP folder to search (default: INBOX).
            sender: Filter by sender address or name.
            subject: Filter by subject text.
            since: Emails on or after this date (DD-Mon-YYYY, e.g. 01-Jan-2025).
            before: Emails before this date (DD-Mon-YYYY).
            unread: If true, only unseen; if false, only seen.
            offset: Pagination offset into results.
            limit: Max results to return (default: 50).
        """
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
            criteria = ["ALL"]

        async with pool.connection() as client:
            await asyncio.to_thread(client.select_folder, folder, readonly=True)

            uids = await asyncio.to_thread(client.search, criteria)
            total = len(uids)

            uids = list(reversed(uids))
            page = uids[offset : offset + limit]

            if not page:
                return {"total": total, "offset": offset, "emails": []}

            raw = await asyncio.to_thread(
                client.fetch, page, ["ENVELOPE", "FLAGS"]
            )

        emails = []
        for uid in page:
            if uid not in raw:
                continue
            data = raw[uid]
            envelope = data.get(b"ENVELOPE")
            flags = data.get(b"FLAGS", ())
            if envelope:
                emails.append(_format_envelope(uid, envelope, flags))

        return {"total": total, "offset": offset, "emails": emails}

    @mcp.tool()
    async def read_email(uid: int, folder: str = "INBOX") -> dict:
        """Read the full content of an email by UID.

        Args:
            uid: The email UID.
            folder: IMAP folder containing the email (default: INBOX).
        """
        async with pool.connection() as client:
            await asyncio.to_thread(client.select_folder, folder, readonly=True)

            raw = await asyncio.to_thread(
                client.fetch, [uid], ["ENVELOPE", "FLAGS", "RFC822"]
            )

        if uid not in raw:
            return {"error": f"Email UID {uid} not found in {folder}."}

        data = raw[uid]
        envelope = data.get(b"ENVELOPE")
        flags = data.get(b"FLAGS", ())

        result = _format_envelope(uid, envelope, flags) if envelope else {"uid": uid}

        rfc822 = data.get(b"RFC822")
        if rfc822:
            msg = email.message_from_bytes(rfc822, policy=email.policy.default)

            # Extract body
            body = None
            if msg.is_multipart():
                for part in msg.walk():
                    ct = part.get_content_type()
                    if ct == "text/plain":
                        body = part.get_content()
                        break
                if body is None:
                    for part in msg.walk():
                        ct = part.get_content_type()
                        if ct == "text/html":
                            body = part.get_content()
                            break
            else:
                body = msg.get_content()

            result["body"] = body or ""

            # List attachments
            attachments = []
            for part in msg.walk():
                if part.get_content_disposition() == "attachment":
                    attachments.append({
                        "filename": part.get_filename() or "unnamed",
                        "content_type": part.get_content_type(),
                        "size": len(part.get_content()),
                    })
            result["attachments"] = attachments

        return result

    @mcp.tool()
    async def get_email_stats() -> list[dict]:
        """Get message count and unread count for every folder."""
        async with pool.connection() as client:
            folders = await asyncio.to_thread(client.list_folders)

        stats = []
        for _flags, _delim, name in folders:
            async with pool.connection() as client:
                info = await asyncio.to_thread(client.select_folder, name, readonly=True)
                total = info.get(b"EXISTS", 0)
                uids = await asyncio.to_thread(client.search, ["UNSEEN"])
                unread = len(uids)
            stats.append({"folder": name, "total": total, "unread": unread})

        return stats
