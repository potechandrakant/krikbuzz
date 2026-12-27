import asyncio
import json
import websockets


async def main():
    # Start listening only for new live events.
    uri = "ws://127.0.0.1:8000/ws?matchId=demo&since=904"

    async with websockets.connect(uri) as ws:
        print("Connected. Waiting for new live events...")

        while True:
            event = json.loads(await ws.recv())

            if event.get("type") == "ball":
                print("\nBALL EVENT")
                print("Sequence:", event.get("seq"))

            elif event.get("type") == "commentary_update":
                print("\nGEMINI COMMENTARY UPDATE")
                print("Sequence:", event.get("seq"))
                print("Commentary:", event.get("commentary"))


try:
    asyncio.run(main())
except KeyboardInterrupt:
    print("\nWebSocket checker stopped.")