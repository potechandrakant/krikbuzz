import asyncio
import json
import urllib.request
import websockets


async def wait_for_ready(ws):
    while True:
        data = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
        if data.get("type") == "ready":
            return


async def next_ball(ws):
    while True:
        data = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
        if data.get("type") == "ball":
            return data


async def main():
    url = "http://127.0.0.1:8001/api/matches/demo/balls?since=0"

    with urllib.request.urlopen(url) as response:
        history = json.load(response)

    last_seq = max((ball["seq"] for ball in history["balls"]), default=0)
    print("Starting sequence:", last_seq)

    url1 = f"ws://127.0.0.1:8001/ws?matchId=demo&since={last_seq}"
    url2 = f"ws://127.0.0.1:8002/ws?matchId=demo&since={last_seq}"

    async with websockets.connect(url1) as ws1, websockets.connect(url2) as ws2:
        await asyncio.gather(wait_for_ready(ws1), wait_for_ready(ws2))
        print("Both WebSockets connected.")

        ball1, ball2 = await asyncio.gather(
            next_ball(ws1),
            next_ball(ws2)
        )

        while ball1["seq"] != ball2["seq"]:
            if ball1["seq"] < ball2["seq"]:
                ball1 = await next_ball(ws1)
            else:
                ball2 = await next_ball(ws2)

        print("Worker 1 received:", ball1["seq"])
        print("Worker 2 received:", ball2["seq"])
        print("Both workers received the same ball event!")


asyncio.run(main())