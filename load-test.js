import ws from "k6/ws";
import http from "k6/http";
import { check } from "k6";
import { Counter, Trend } from "k6/metrics";

const liveBallLatency = new Trend("live_ball_latency_ms", true);
const liveBallSamples = new Counter("live_ball_samples");

const baseUrl = __ENV.KRIKBUZZ_WS_URL || "ws://localhost:8000/ws?matchId=demo&since=0";
const vus = Number(__ENV.KRIKBUZZ_VUS || 50);
const duration = __ENV.KRIKBUZZ_DURATION || "30s";

export const options = {
  vus,
  duration,
  thresholds: {
    checks: ["rate>0.99"],
    ws_connecting: ["p(95)<1000"],
    live_ball_samples: ["count>0"],
    live_ball_latency_ms: ["p(95)<1000"],
  },
};

export default function () {
  const apiUrl = baseUrl.replace(/^ws/, "http").replace(/\/ws(?:\?.*)?$/, "/api/matches/demo/balls?since=0");
  const replayResponse = http.get(apiUrl);
  let since = 0;
  let hasCurrentBalls = false;
  try {
    const replay = replayResponse.json("balls");
    if (Array.isArray(replay) && replay.length > 0) {
      since = replay[replay.length - 1].seq;
      hasCurrentBalls = Number.isInteger(since) && since > 0;
    }
  } catch {
    // The per-iteration checks below report the unusable API response.
  }
  check(replayResponse, {
    "replay API returns current balls": (response) => response.status === 200 && hasCurrentBalls,
  });
  const url = baseUrl.replace(/([?&]since=)\d+/, `$1${since}`);
  let lastSeq = since;
  const response = ws.connect(url, {}, function (socket) {
    let gotReady = false;
    socket.on("message", (data) => {
      let event;
      try {
        event = JSON.parse(data);
      } catch {
        check(false, { "websocket messages are valid JSON": () => false });
        return;
      }
      if (event.type === "ready") {
        gotReady = true;
        check(event.matchId, { "ready event matches requested match": (id) => id === "demo" });
      }
      if (event.type === "ball") {
        check(event.seq, { "ball event has an increasing sequence": (seq) => Number.isInteger(seq) && seq > lastSeq });
        lastSeq = event.seq;
        if (gotReady && event.createdAt) {
          const latencyMs = Date.now() - Date.parse(event.createdAt);
          liveBallSamples.add(1);
          liveBallLatency.add(latencyMs);
          check(latencyMs, { "live ball arrives within one second": (value) => Number.isFinite(value) && value >= 0 && value < 1000 });
        }
      }
    });
    socket.on("close", () => check(gotReady, { "ready event was received": () => gotReady }));
    socket.on("open", () => check(true, { "websocket opened": () => true }));
    socket.setInterval(() => socket.ping(), 1000);
    socket.setTimeout(() => socket.close(), 25000);
  });
  check(response, { "websocket connection upgraded": (r) => r && r.status === 101 });
}
