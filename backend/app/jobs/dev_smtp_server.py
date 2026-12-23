import asyncio
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("smartnews.dev_smtp")


async def handle_smtp_client(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
) -> None:
    peer = writer.get_extra_info("peername")
    writer.write(b"220 smartnews.local ESMTP DevSMTP\r\n")
    await writer.drain()

    sender = ""
    recipients: list[str] = []

    try:
        while True:
            raw_line = await reader.readline()
            if not raw_line:
                break
            line = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
            upper = line.upper()

            if upper.startswith("EHLO") or upper.startswith("HELO"):
                writer.write(b"250-smartnews.local Hello\r\n250 SIZE 10485760\r\n")
            elif upper.startswith("MAIL FROM:"):
                sender = line[10:].strip()
                writer.write(b"250 OK\r\n")
            elif upper.startswith("RCPT TO:"):
                recipients.append(line[8:].strip())
                writer.write(b"250 OK\r\n")
            elif upper == "DATA":
                writer.write(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                await writer.drain()
                data_lines: list[str] = []
                while True:
                    msg_line = await reader.readline()
                    if not msg_line:
                        break
                    decoded = msg_line.decode("utf-8", errors="replace")
                    if decoded in (".\r\n", ".\n"):
                        break
                    data_lines.append(decoded)
                body = "".join(data_lines)
                logger.info(
                    "Received SMTP message from=%s to=%s (%d bytes)",
                    sender,
                    recipients,
                    len(body),
                )
                print("=" * 72)
                print(f"FROM: {sender}")
                print(f"TO: {', '.join(recipients)}")
                print("-" * 72)
                print(body[:4000])
                print("=" * 72)
                writer.write(b"250 OK: queued for local inspection\r\n")
                recipients = []
            elif upper == "NOOP":
                writer.write(b"250 OK\r\n")
            elif upper == "RSET":
                sender = ""
                recipients = []
                writer.write(b"250 OK\r\n")
            elif upper == "QUIT":
                writer.write(b"221 Bye\r\n")
                await writer.drain()
                break
            else:
                writer.write(b"250 OK\r\n")

            await writer.drain()
    except Exception as exc:
        logger.debug("SMTP client %s closed: %s", peer, exc)
    finally:
        writer.close()
        await writer.wait_closed()


async def run_dev_smtp_server(host: str = "127.0.0.1", port: int = 1025) -> None:
    server = await asyncio.start_server(handle_smtp_client, host, port)
    logger.info(
        "SmartNews local dev SMTP server listening on %s:%d (prints emails to stdout)",
        host,
        port,
    )
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(run_dev_smtp_server())
    except KeyboardInterrupt:
        logger.info("Local dev SMTP server stopped.")
