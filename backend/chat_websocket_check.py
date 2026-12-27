
import asyncio
import json
import uuid

import httpx
import websockets

HTTP_URL = "http://127.0.0.1:8001"
WS_URL_1 = "ws://127.0.0.1:8001/ws"
WS_URL_2 = "ws://127.0.0.1:8002/ws"


async def receive_chat(ws):
    while True:
        event = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
        if event.get("type") == "chat":
            return event


async def main():
    async with httpx.AsyncClient(base_url=HTTP_URL) as client:
        signup = await client.post(
            "/api/auth/signup",
            json={
                "email": f"redis-chat-{uuid.uuid4().hex}@example.com",
                "password": "SecurePassword123",
            },
        )
        assert signup.status_code == 200, signup.text

        token = signup.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        history = await client.get("/api/matches/demo/balls?since=0")
        assert history.status_code == 200, history.text

        latest_seq = max(
            (ball["seq"] for ball in history.json()["balls"]),
            default=0,
        )

        uri1 = f"{WS_URL_1}?matchId=demo&since={latest_seq}"
        uri2 = f"{WS_URL_2}?matchId=demo&since={latest_seq}"

        async with (
            websockets.connect(uri1) as fan_one,
            websockets.connect(uri2) as fan_two,
        ):
            print("Fan 1 connected to Worker 1.")
            print("Fan 2 connected to Worker 2.")

            await asyncio.sleep(1)

            message = f"Redis cross-worker test {uuid.uuid4().hex[:8]}"

            response = await client.post(
                "/api/matches/demo/chat",
                json={"text": message},
                headers=headers,
            )
            assert response.status_code == 200, response.text

            event_one, event_two = await asyncio.gather(
                receive_chat(fan_one),
                receive_chat(fan_two),
            )

            assert event_one["text"] == message
            assert event_two["text"] == message

            print("Fan 1 received the message.")
            print("Fan 2 received the message.")
            print("SUCCESS: Redis cross-worker chat delivery verified!")


if __name__ == "__main__":
    asyncio.run(main())
