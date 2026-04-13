import asyncio
import imaplib
import logging
import ssl
from contextlib import asynccontextmanager

from imapclient import IMAPClient

log = logging.getLogger("protonmail_mcp.imap_pool")

# Python 3.14 made IMAP4.file a read-only property, breaking imapclient's
# starttls() which assigns self._imap.file. Patch in a setter that writes
# to the underlying _file attribute so STARTTLS works.
_file_prop = imaplib.IMAP4.__dict__.get("file")
if isinstance(_file_prop, property) and _file_prop.fset is None:
    log.info("Patching imaplib.IMAP4.file property to add setter (Python 3.12+ fix)")
    imaplib.IMAP4.file = property(  # type: ignore[assignment]
        fget=_file_prop.fget,
        fset=lambda self, value: setattr(self, "_file", value),
    )
else:
    log.info("imaplib.IMAP4.file patch not needed (fset=%s, type=%s)",
             getattr(_file_prop, "fset", "N/A"), type(_file_prop).__name__)


class IMAPPool:
    def __init__(self, host: str, port: int, username: str, password: str, pool_size: int = 3):
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self._semaphore = asyncio.Semaphore(pool_size)
        self._pool: list[IMAPClient] = []
        self._lock = asyncio.Lock()

    def _make_ssl_context(self) -> ssl.SSLContext:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx

    def _create_connection(self) -> IMAPClient:
        ctx = self._make_ssl_context()
        log.debug("Creating IMAP connection to %s:%s", self.host, self.port)

        # Try STARTTLS first, fall back to manual TLS wrapping if the
        # imapclient/imaplib property bug bites us despite the patch.
        try:
            client = IMAPClient(self.host, port=self.port, ssl=False)
            log.debug("Connected (plaintext), attempting STARTTLS...")
            client.starttls(ssl_context=ctx)
            log.debug("STARTTLS succeeded")
        except AttributeError as e:
            if "file" in str(e) or "setter" in str(e) or "no setter" in str(e):
                log.warning("STARTTLS hit property bug (%s), using manual TLS wrap", e)
                client = IMAPClient(self.host, port=self.port, ssl=False)
                # Do STARTTLS at the raw imaplib level, writing _file directly
                typ, data = client._imap._simple_command("STARTTLS")
                if typ != "OK":
                    raise ConnectionError(f"STARTTLS rejected: {data}")
                client._imap.sock = ctx.wrap_socket(client._imap.sock, server_hostname=self.host)
                client._imap._file = client._imap.sock.makefile("rb")
                client._imap._tls_established = True
                client._starttls_done = True
                log.debug("Manual STARTTLS succeeded")
            else:
                raise

        log.debug("Logging in as %s", self.username)
        try:
            client.login(self.username, self.password)
            log.info("IMAP login successful")
        except Exception as e:
            log.error("IMAP login failed: %s", e)
            raise
        return client

    def _health_check(self, client: IMAPClient) -> bool:
        try:
            client.noop()
            return True
        except Exception as e:
            log.warning("Health check failed: %s", e)
            return False

    @asynccontextmanager
    async def connection(self):
        await self._semaphore.acquire()
        client = None
        try:
            async with self._lock:
                if self._pool:
                    client = self._pool.pop()
                    log.debug("Reusing pooled connection (%d remaining)", len(self._pool))

            if client is not None:
                healthy = await asyncio.to_thread(self._health_check, client)
                if not healthy:
                    log.info("Pooled connection unhealthy, reconnecting")
                    try:
                        await asyncio.to_thread(client.logout)
                    except Exception:
                        pass
                    client = None

            if client is None:
                client = await asyncio.to_thread(self._create_connection)

            yield client

            # Return to pool
            async with self._lock:
                self._pool.append(client)
                client = None  # Prevent cleanup below
        except Exception as e:
            log.error("Connection error: %s: %s", type(e).__name__, e)
            raise
        finally:
            if client is not None:
                try:
                    await asyncio.to_thread(client.logout)
                except Exception:
                    pass
            self._semaphore.release()

    async def close(self):
        async with self._lock:
            for client in self._pool:
                try:
                    await asyncio.to_thread(client.logout)
                except Exception:
                    pass
            self._pool.clear()
