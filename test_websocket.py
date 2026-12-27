
import asyncio
import json
import websockets


async def main():
    url = "ws://127.0.0.1:8000/ws?matchId=demo&since=82"

    try:
        async with websockets.connect(url) as ws:
            print("Connected to Krikbuzz Live")

            for _ in range(5):
                message = await asyncio.wait_for(
                    ws.recv(),
                    timeout=15
                )
                data = json.loads(message)
                print(json.dumps(data, indent=2))

    except asyncio.TimeoutError:
        print("No event received within 15 seconds")

    except Exception as error:
        print("WebSocket error:", error)


asyncio.run(main())
