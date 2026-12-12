"""Entrada local da demonstração offline. Encaminha o fluxo apenas a app:8000 na rede interna."""

import asyncio


async def copy(source: asyncio.StreamReader, destination: asyncio.StreamWriter):
    while data := await asyncio.wait_for(source.read(65536), timeout=300):
        destination.write(data)
        await destination.drain()
    destination.write_eof()


async def forward(client: asyncio.StreamReader, browser: asyncio.StreamWriter):
    try:
        server, app = await asyncio.wait_for(asyncio.open_connection("app", 8000), timeout=5)
        try:
            # Cancela a outra direção se uma das conexões falhar.
            try:
                async with asyncio.TaskGroup() as group:
                    group.create_task(copy(client, app))
                    group.create_task(copy(server, browser))
            except* OSError:
                pass
        finally:
            app.close()
    except OSError:
        browser.write(b"HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\nContent-Length: 0\r\n\r\n")
    finally:
        browser.close()


async def main():
    listener = await asyncio.start_server(forward, "0.0.0.0", 8000)
    async with listener:
        await listener.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
