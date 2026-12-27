import asyncio
import json
import websockets

async def main():
    url = "ws://127.0.0.1:8000/ws?matchId=demo&since=208"

    try:
        async with websockets.connect(url) as ws:
            print("WebSocket connected successfully")

            for _ in range(5):
                message = await asyncio.wait_for(ws.recv(), timeout=15)
                data = json.loads(message)

                print(json.dumps(data, indent=2))

                if data.get("type") == "ball":
                    print("Received ball sequence:", data.get("seq"))

    except Exception as error:
        print("WebSocket test error:", error)

asyncio.run(main())