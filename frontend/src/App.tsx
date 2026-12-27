import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Link, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  CircleUser,
  Home,
  MessageSquare,
  Moon,
  RefreshCw,
  Send,
  ShieldCheck,
  Sun,
  Trophy,
  Zap,
} from "lucide-react";
import { apiClient, apiErrorMessage, getMatchWebSocketUrl } from "./api";

const MatchAnalytics = lazy(() => import("./MatchAnalytics"));
const demoChatQueryKey = ["chat", "demo"] as const;
const EMPTY_CHAT_MESSAGES: ChatMessage[] = [];

type MatchData = {
  id: string;
  title: string;
  teamA: string;
  teamB: string;
  venue: string;
  matchFormat: string;
  status: string;
  result: string | null;
  innings: number;
  battingTeam: string;
  bowlingTeam: string;
  totalRuns: number;
  wickets: number;
  overs: number;
  legalBalls: number;
  runRate: number;
  scorecards: Array<{
    innings: number;
    battingTeam: string;
    bowlingTeam: string;
    totalRuns: number;
    wickets: number;
    overs: string;
    runRate: number;
    extras: number;
    extrasBreakdown: { byes: number; legByes: number; wides: number; noBalls: number };
    fallOfWickets: Array<{ wicket: number; score: number; batter: string; over: string }>;
    partnerships: Array<{ wicket: number; runs: number; balls: number; batters: string[]; current?: boolean }>;
    oversSummary: Array<{ over: number; runs: number; wickets: number; total: number }>;
    target: number | null;
    status: string;
    batting: Array<{ name: string; dismissal: string | null; status: string; runs: number; balls: number; fours: number; sixes: number; strikeRate: number }>;
    bowling: Array<{ name: string; overs: string; legalBalls: number; runs: number; wickets: number; maidens: number; wides: number; noBalls: number; dots: number; economy: number }>;
  }>;
  recent: Array<{ seq: number; runs: number; isWicket: boolean; label: string; commentary: string }>;
};

type LiveBallEvent = {
  type: "ball";
  seq: number;
  innings: number;
  over: number;
  ball: number;
  runs: number;
  totalRuns: number;
  wickets: number;
  commentary: string;
};

type ChatMessage = {
  id: string;
  user: string;
  text: string;
  createdAt: string;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isChatEvent(value: unknown): value is ChatMessage & { type: "chat" } {
  return isRecord(value)
    && value.type === "chat"
    && typeof value.id === "string"
    && typeof value.user === "string"
    && typeof value.text === "string"
    && typeof value.createdAt === "string";
}

function mergeChatMessages(current: ChatMessage[] = [], incoming: ChatMessage): ChatMessage[] {
  if (current.some((message) => message.id === incoming.id)) return current;
  return [...current, incoming].sort(
    (left, right) => Date.parse(left.createdAt) - Date.parse(right.createdAt),
  );
}

function isLiveBallEvent(value: unknown): value is LiveBallEvent {
  return isRecord(value)
    && value.type === "ball"
    && Number.isSafeInteger(value.seq)
    && Number.isSafeInteger(value.innings)
    && Number.isSafeInteger(value.over)
    && Number.isSafeInteger(value.ball)
    && typeof value.runs === "number"
    && typeof value.totalRuns === "number"
    && typeof value.wickets === "number"
    && typeof value.commentary === "string";
}

async function getMatch() {
  const { data } = await apiClient.get<MatchData>("/api/matches/demo");
  if (!Array.isArray(data?.recent) || !Array.isArray(data.scorecards)) {
    throw new Error("The match API returned an invalid response.");
  }
  return data;
}

type AuthUser = {
  id: string;
  name: string;
  email: string;
  role: "fan" | "admin";
};

function getStoredUser(): AuthUser | null {
  try {
    const value = localStorage.getItem("user");
    if (!value) return null;
    const user: unknown = JSON.parse(value);
    return isRecord(user)
      && typeof user.id === "string"
      && typeof user.name === "string"
      && typeof user.email === "string"
      && (user.role === "fan" || user.role === "admin")
      ? { id: user.id, name: user.name, email: user.email, role: user.role }
      : null;
  } catch {
    return null;
  }
}

function setStoredSession(token: string, user: AuthUser) {
  localStorage.setItem("token", token);
  localStorage.setItem("user", JSON.stringify(user));
  window.dispatchEvent(new Event("krikbuzz-auth"));
}

function clearStoredSession() {
  localStorage.removeItem("token");
  localStorage.removeItem("user");
  window.dispatchEvent(new Event("krikbuzz-auth"));
}

function useAuth() {
  const [user, setUser] = useState<AuthUser | null>(() =>
    localStorage.getItem("token") ? getStoredUser() : null,
  );

  useEffect(() => {
    const sync = () => {
      setUser(localStorage.getItem("token") ? getStoredUser() : null);
    };
    window.addEventListener("krikbuzz-auth", sync);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener("krikbuzz-auth", sync);
      window.removeEventListener("storage", sync);
    };
  }, []);

  return { user, isAuthenticated: Boolean(user && localStorage.getItem("token")) };
}

function useMatchLive() {
  const [match, setMatch] = useState<MatchData | null>(null);
  const [status, setStatus] = useState("Connecting");
  const latestSeq = useRef(0);
  const query = useQuery({ queryKey: ["match", "demo"], queryFn: getMatch, refetchInterval: 4000 });

  useEffect(() => {
    if (query.data) {
      const querySeq = query.data.recent?.at(-1)?.seq ?? 0;
      if (querySeq >= latestSeq.current) {
        latestSeq.current = querySeq;
        setMatch(query.data);
      }
    }
  }, [query.data]);

  useEffect(() => {
    let socket: WebSocket | null = null;
    let retry: number | undefined;
    let stopped = false;

    const connect = () => {
      socket = new WebSocket(getMatchWebSocketUrl("demo", latestSeq.current));
      socket.onopen = () => setStatus("LIVE");
      socket.onmessage = (event) => {
        let message: unknown;
        try {
          message = JSON.parse(event.data);
        } catch {
          setStatus("Invalid live update");
          return;
        }
        if (isLiveBallEvent(message)) {
          if (message.seq <= latestSeq.current) return;
          latestSeq.current = message.seq;
          setMatch((current) => current && current.status !== "completed" && message.innings === current.innings ? {
            ...current,
            totalRuns: message.totalRuns,
            wickets: message.wickets,
            overs: message.over - 1 + message.ball / 10,
            recent: [
              ...current.recent,
              {
                seq: message.seq,
                runs: message.runs,
                isWicket: message.wickets > current.wickets,
                label: message.commentary?.toLowerCase().includes("wicket") ? "W" : String(message.runs),
                commentary: message.commentary,
              },
            ].slice(-6),
          } : current);
        }
        if (isRecord(message) && (message.type === "innings" || message.type === "match_result" || message.type === "match_reset")) {
          void getMatch().then(setMatch);
          if (message.type === "match_reset") setStatus("LIVE");
        }
        if (isRecord(message) && message.type === "ping") setStatus("LIVE");
      };
      socket.onclose = () => {
        setStatus("Reconnecting");
        if (!stopped) retry = window.setTimeout(connect, 2000);
      };
    };
    connect();
    return () => {
      stopped = true;
      if (retry) window.clearTimeout(retry);
      socket?.close();
    };
  }, []);

  return { match, status, refresh: query.refetch, error: query.error };
}

function Nav() {
  const navigate = useNavigate();
  const { user, isAuthenticated } = useAuth();
  const [dark, setDark] = useState(() => (localStorage.getItem("theme") || "dark") === "dark");
  useEffect(() => {
    const theme = dark ? "dark" : "light";
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("theme", theme);
  }, [dark]);
  const logout = () => {
    clearStoredSession();
    navigate("/");
  };
  return (
    <>
    <nav className="nav">
      <Link className="brand" to="/">Krikbuzz <span>Live</span></Link>
      <div className="nav-links">
        <Link to="/">Home</Link>
        <Link to="/match">Live</Link>
        <Link to="/predictions">Predict</Link>
        <Link to="/leaderboard">Leaderboard</Link>
        <Link to="/chat">Chat</Link>
          {user?.role === "admin" && <Link to="/admin">Admin</Link>}
      </div>
      <div className="nav-actions">
        <button className="icon-button" aria-label={dark ? "Switch to light theme" : "Switch to dark theme"} title={dark ? "Light mode" : "Dark mode"} onClick={() => setDark(!dark)}>
          {dark ? <Sun size={18} /> : <Moon size={18} />}
        </button>
        {isAuthenticated ? (
          <>
            <span className="nav-user"><CircleUser size={18} /><span>{user?.name}</span></span>
            <Link className="button secondary" to="/profile">Profile</Link>
            <button className="button secondary" type="button" onClick={logout}>Sign out</button>
          </>
        ) : (
          <Link className="button secondary" to="/login">Sign in</Link>
        )}
      </div>
    </nav>
    <nav className={`mobile-nav ${user?.role === "admin" ? "admin-mobile-nav" : ""}`} aria-label="Primary navigation">
      <Link to="/"><Home size={19} /><span>Home</span></Link>
      <Link to="/match"><Activity size={19} /><span>Matches</span></Link>
      <Link to="/predictions"><Zap size={19} /><span>Predict</span></Link>
      <Link to="/chat"><MessageSquare size={19} /><span>Chat</span></Link>
      <Link to={isAuthenticated ? "/profile" : "/login"}><CircleUser size={19} /><span>Profile</span></Link>
      {user?.role === "admin" && <Link to="/admin"><ShieldCheck size={19} /><span>Admin</span></Link>}
    </nav>
    </>
  );
}

function AppLayout({ children }: { children: React.ReactNode }) {
  return <><Nav /><main>{children}</main></>;
}

function Landing() {
  const { match, status } = useMatchLive();
  return (
    <AppLayout>
      <section className="hero">
        <div>
          <span className="eyebrow"><Activity size={15} /> LIVE MATCH CENTRE</span>
          <h1>Every ball.<br /><span>Every moment.</span></h1>
          <p>Follow live cricket, predict the next over, and join the conversation with fans around the world.</p>
          <div className="hero-actions">
            <Link className="button" to="/match">Watch live <Zap size={17} /></Link>
            <Link className="button secondary" to="/predictions">Make a prediction</Link>
          </div>
        </div>
        {match && <MatchCard match={match} status={status} />}
      </section>
      <section className="features">
        {[
          [BarChart3, "Live scorecards", "Ball-by-ball data and complete innings statistics."],
          [Trophy, "Fan predictions", "Call the next over and climb the leaderboard."],
          [MessageSquare, "Real-time chat", "Talk with fans as every delivery unfolds."],
          [ShieldCheck, "AI match assistant", "Ask grounded questions about the current match."],
        ].map(([Icon, title, text]) => (
          <article className="feature" key={String(title)}>
            <div className="feature-icon">{Icon && <Icon size={22} />}</div>
            <h3>{String(title)}</h3><p>{String(text)}</p>
          </article>
        ))}
      </section>
    </AppLayout>
  );
}

function MatchCard({ match, status }: { match: MatchData; status: string }) {
  return (
    <article className="match-card">
      <header>
        <span>{match.matchFormat} · {match.status === "completed" ? "Final" : "Live"}</span>
        {match.status === "completed"
          ? <b className="match-complete">RESULT</b>
          : <b className="live"><i /> {status}</b>}
      </header>
      <div className="teams">
        <div><div className="team-logo">{match.teamA.slice(0, 2).toUpperCase()}</div><strong>{match.teamA}</strong></div>
        <div className="score"><strong>{match.totalRuns}/{match.wickets}</strong><span>{match.battingTeam} batting · {match.overs} overs · RR {match.runRate}</span></div>
        <div><div className="team-logo away">{match.teamB.slice(0, 2).toUpperCase()}</div><strong>{match.teamB}</strong></div>
      </div>
      <div className="venue">{match.venue}</div>
    </article>
  );
}

function MatchCentre() {
  const { match, status, refresh, error } = useMatchLive();
  const { user } = useAuth();
  const [restarting, setRestarting] = useState(false);
  const [restartError, setRestartError] = useState("");
  const restartMatch = async () => {
    const token = localStorage.getItem("token");
    if (!token) {
      setRestartError("Sign in as an admin to restart the match.");
      return;
    }
    setRestarting(true);
    setRestartError("");
    try {
      await apiClient.post("/api/matches/demo/restart");
      await refresh();
    } catch (error: unknown) {
      setRestartError(apiErrorMessage(error, "Could not restart the match."));
    } finally {
      setRestarting(false);
    }
  };
  if (!match && error) {
    return <AppLayout><div className="loading" role="alert">Unable to load the match. Check the backend connection and try again.</div></AppLayout>;
  }
  if (!match) return <AppLayout><div className="loading">Loading live match…</div></AppLayout>;
  return (
    <AppLayout>
      <div className="page-heading">
        <div><span className="eyebrow">LIVE MATCH CENTRE</span><h1>{match.teamA} vs {match.teamB}</h1></div>
        {match.status === "completed"
          ? <b className="match-complete">FINAL</b>
          : <b className="live"><i /> {status}</b>}
      </div>
      <MatchCard match={match} status={status} />
      {match.result && (
        <article className="match-result">
          <span className="eyebrow">MATCH RESULT</span>
          <h2>{match.result}</h2>
          <p>Both innings are complete. Final scorecards are shown below.</p>
          {user?.role === "admin" && (
            <button className="button restart-button" disabled={restarting} onClick={restartMatch}>
              <RefreshCw size={16} className={restarting ? "spinning" : ""} />
              {restarting ? "Restarting…" : "Restart match"}
            </button>
          )}
          {restartError && <p className="notice">{restartError}</p>}
        </article>
      )}
      <Scorecards match={match} />
      <Suspense fallback={<div className="panel chart-empty">Loading match analytics…</div>}>
        <MatchAnalytics match={match} />
      </Suspense>
      <section className="match-grid">
        <article className="panel">
          <h2>Recent deliveries</h2>
          <div className="balls">{match.recent.map((b) => <span className={`ball ${b.isWicket ? "wicket" : b.runs >= 4 ? "boundary" : ""}`} key={b.seq}>{b.label}</span>)}</div>
          <div className="commentary">{match.recent.slice(-3).reverse().map((b) => <p key={b.seq}><b>{b.label}</b> {b.commentary}</p>)}</div>
        </article>
        <article className="panel"><h2>AI Match Assistant</h2><AskMatch /></article>
      </section>
    </AppLayout>
  );
}

function Scorecards({ match }: { match: MatchData }) {
  const teams = [match.teamA, match.teamB];
  return (
    <section className="scorecards">
      <div className="scorecards-heading">
        <div><span className="eyebrow">MATCH STATISTICS</span><h2>Live scorecard</h2></div>
        <span className="scorecards-update"><i /> Refreshes live</span>
      </div>
      <div className="scorecard-grid">
        {teams.map((team) => {
          const innings = [...match.scorecards].reverse().find((scorecard) => scorecard.battingTeam === team);
          return (
            <article className="panel scorecard" key={team}>
              <header className="scorecard-header">
                <div><span className="eyebrow">{innings ? `INNINGS ${innings.innings}` : "INNINGS"}</span><h3>{team}</h3></div>
                {innings
                  ? <strong className="innings-total">{innings.totalRuns}/{innings.wickets}<small>{innings.overs} ov</small></strong>
                  : <span className="innings-pending">Yet to bat</span>}
              </header>
              {innings ? (
                <>
                  <div className="scorecard-summary">
                    <span>Run rate <b>{innings.runRate.toFixed(2)}</b></span>
                    <span>Extras <b>{innings.extras}</b></span>
                    {innings.target && <span>Target <b>{innings.target}</b></span>}
                    <span>{innings.status === "completed" ? "Innings complete" : "Innings in progress"}</span>
                  </div>
                  <h4>Batting</h4>
                  {innings.batting.length ? (
                    <div className="score-table-wrap">
                      <table className="score-table">
                        <thead><tr><th>Batter</th><th>Dismissal</th><th>R</th><th>B</th><th>4s</th><th>6s</th><th>SR</th></tr></thead>
                        <tbody>{innings.batting.map((batter) => (
                          <tr key={batter.name}>
                            <td>{batter.name}<small className="batting-state">{batter.status}</small></td>
                            <td className="dismissal">{batter.dismissal || "not out"}</td>
                            <td>{batter.runs}</td><td>{batter.balls}</td><td>{batter.fours}</td><td>{batter.sixes}</td><td>{batter.strikeRate.toFixed(1)}</td>
                          </tr>
                        ))}</tbody>
                      </table>
                    </div>
                  ) : <p className="scorecard-empty">No batting deliveries yet.</p>}
                  <h4>Bowling <small>({innings.bowlingTeam})</small></h4>
                  {innings.bowling.length ? (
                    <div className="score-table-wrap">
                      <table className="score-table bowling-table">
                        <thead><tr><th>Bowler</th><th>O</th><th>M</th><th>R</th><th>W</th><th>WD</th><th>NB</th><th>ECON</th></tr></thead>
                        <tbody>{innings.bowling.map((bowler) => (
                          <tr key={bowler.name}><td>{bowler.name}</td><td>{bowler.overs}</td><td>{bowler.maidens}</td><td>{bowler.runs}</td><td>{bowler.wickets}</td><td>{bowler.wides}</td><td>{bowler.noBalls}</td><td>{bowler.economy.toFixed(1)}</td></tr>
                        ))}</tbody>
                      </table>
                    </div>
                  ) : <p className="scorecard-empty">Bowling figures will appear when the innings starts.</p>}
                  <div className="scorecard-detail-grid">
                    <section>
                      <h4>Extras <b>{innings.extras}</b></h4>
                      <p className="scorecard-detail-line">
                        B {innings.extrasBreakdown.byes} · LB {innings.extrasBreakdown.legByes} ·
                        WD {innings.extrasBreakdown.wides} · NB {innings.extrasBreakdown.noBalls}
                      </p>
                    </section>
                    <section>
                      <h4>Fall of wickets</h4>
                      {innings.fallOfWickets.length
                        ? <p className="scorecard-detail-line">{innings.fallOfWickets.map((fall) => `${fall.wicket}-${fall.score} (${fall.batter}, ${fall.over})`).join(" · ")}</p>
                        : <p className="scorecard-detail-line">No wickets</p>}
                    </section>
                  </div>
                  <h4>Partnerships</h4>
                  {innings.partnerships.length
                    ? <div className="partnership-list">{innings.partnerships.map((partnership) => (
                      <div className="partnership" key={`${partnership.wicket}-${partnership.runs}`}>
                        <b>{partnership.wicket === 1 ? "1st" : `${partnership.wicket}${partnership.wicket === 2 ? "nd" : partnership.wicket === 3 ? "rd" : "th"}`} wicket</b>
                        <span>{partnership.runs} runs · {partnership.balls} balls</span>
                        <small>{partnership.batters.join(" & ")}{partnership.current ? " · current" : ""}</small>
                      </div>
                    ))}</div>
                    : <p className="scorecard-empty">Partnerships appear with the first delivery.</p>}
                  <h4>Over-by-over</h4>
                  {innings.oversSummary.length
                    ? <div className="over-summary">{innings.oversSummary.map((over) => (
                      <div className="over-summary-item" key={over.over}>
                        <b>O{over.over}</b><span>{over.runs}{over.wickets ? `/${over.wickets}` : ""}</span><small>{over.total} total</small>
                      </div>
                    ))}</div>
                    : <p className="scorecard-empty">Over totals appear after the first delivery.</p>}
                </>
              ) : <p className="scorecard-empty">Scorecard will appear when this team begins batting.</p>}
            </article>
          );
        })}
      </div>
    </section>
  );
}

function Predictions() {
  const [bucket, setBucket] = useState("6-10");
  const [message, setMessage] = useState("");
  const queryClient = useQueryClient();
  const { data: match } = useQuery({ queryKey: ["match", "demo"], queryFn: getMatch, refetchInterval: 4000 });
  const predictionsQuery = useQuery({
    queryKey: ["predictions", "demo", "mine"],
    queryFn: async () => (await apiClient.get<UserPrediction[]>("/api/matches/demo/predictions/mine")).data,
    enabled: Boolean(localStorage.getItem("token")),
    refetchInterval: 4000,
  });
  const nextOver = match ? Math.floor((match.legalBalls + 5) / 6) + 1 : null;
  const canPredict = match?.status === "live" && nextOver !== null && nextOver <= 20;
  const currentPrediction = predictionsQuery.data?.find(
    (prediction) => prediction.innings === match?.innings && prediction.over === nextOver,
  );
  const predictionStatus = currentPrediction?.status === "scored"
    ? "Scored"
    : currentPrediction ? "Submitted"
      : canPredict ? "Open" : "Locked";
  const submit = async () => {
    const token = localStorage.getItem("token");
    if (!token) { setMessage("Please sign in before predicting."); return; }
    if (!canPredict || !match || nextOver === null) {
      setMessage("Predictions are unavailable because the match is complete.");
      return;
    }
    try {
      await apiClient.post("/api/matches/demo/predictions", { innings: match.innings, over: nextOver, bucket });
      setMessage(`Prediction submitted for over ${nextOver}.`);
      await queryClient.invalidateQueries({ queryKey: ["predictions", "demo", "mine"] });
    } catch (error: unknown) {
      setMessage(apiErrorMessage(error, "Unable to submit prediction."));
    }
  };
  const recentPredictions = [...(predictionsQuery.data ?? [])].reverse().slice(0, 5);
  return (
    <AppLayout>
      <div className="page-heading">
        <div><span className="eyebrow">NEXT OVER</span><h1>Make your prediction</h1></div>
      </div>
      <article className="panel prediction-panel">
        <div className="prediction-status-row">
          <div>
            <h2>How many runs will be scored?</h2>
            <p>{canPredict && match && nextOver
              ? `${match.battingTeam} · innings ${match.innings} · over ${nextOver}`
              : "Predictions are unavailable while no innings is live."}</p>
          </div>
          <span className={`prediction-status ${predictionStatus.toLowerCase()}`}>
            {predictionsQuery.isPending ? "Loading" : predictionStatus}
          </span>
        </div>
        <div className="bucket-row">
          {["0-5", "6-10", "11+"].map((option) => (
            <button
              type="button"
              className={bucket === option ? "selected" : ""}
              onClick={() => setBucket(option)}
              key={option}
              disabled={!canPredict || Boolean(currentPrediction)}
            >
              {option} runs
            </button>
          ))}
        </div>
        <button
          className="button"
          type="button"
          disabled={!canPredict || Boolean(currentPrediction) || predictionsQuery.isPending}
          onClick={() => void submit()}
        >
          {currentPrediction ? "Prediction submitted" : "Submit prediction"}
        </button>
        {message && <p className="notice">{message}</p>}
      </article>
      <section className="panel prediction-history">
        <h2>Your recent predictions</h2>
        {predictionsQuery.isError ? <p className="notice">Unable to load your prediction history.</p>
          : recentPredictions.length ? recentPredictions.map((prediction) => (
            <div className="prediction-history-row" key={`${prediction.innings}-${prediction.over}`}>
              <span>Innings {prediction.innings} · Over {prediction.over}</span>
              <strong>{prediction.bucket} runs</strong>
              <span className={`prediction-status ${prediction.status}`}>
                {prediction.status === "scored" ? `${prediction.points} pts` : prediction.status}
              </span>
            </div>
          )) : <p className="scorecard-empty">Your submitted predictions will appear here.</p>}
      </section>
    </AppLayout>
  );
}

function Leaderboard() {
  const { data = [] } = useQuery({
    queryKey: ["leaderboard"],
    queryFn: async () => (await apiClient.get<LeaderboardRow[]>("/api/matches/demo/leaderboard")).data,
    refetchInterval: 10000,
  });
  return <AppLayout><div className="page-heading"><div><span className="eyebrow">FAN RANKINGS</span><h1>Leaderboard</h1></div></div><div className="panel table"><div className="table-head"><span>Rank</span><span>Fan</span><span>Points</span><span>Accuracy</span></div>{data.map((row) => <div className="table-row" key={row.rank}><span>#{row.rank}</span><strong>{row.name}</strong><span>{row.points}</span><span>{row.accuracy}%</span></div>)}</div></AppLayout>;
}

type LeaderboardRow = { rank: number; name: string; points: number; correct: number; total: number; accuracy: number };
type UserPrediction = {
  innings: number;
  over: number;
  bucket: string;
  points: number;
  status: "pending" | "scored";
};

function Chat() {
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [connectionStatus, setConnectionStatus] = useState("Connecting");
  const queryClient = useQueryClient();
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const { data: match } = useQuery({ queryKey: ["match", "demo"], queryFn: getMatch });
  const messagesQuery = useQuery({
    queryKey: demoChatQueryKey,
    queryFn: async () => (await apiClient.get<ChatMessage[]>("/api/matches/demo/chat?limit=100")).data,
  });
  const messages = messagesQuery.data ?? EMPTY_CHAT_MESSAGES;
  const latestSeq = match?.recent.at(-1)?.seq ?? 0;

  useEffect(() => {
    let socket: WebSocket | null = null;
    let retry: number | undefined;
    let stopped = false;

    const connect = () => {
      socket = new WebSocket(getMatchWebSocketUrl("demo", latestSeq));
      socket.onopen = () => setConnectionStatus("Connected");
      socket.onmessage = (event) => {
        let payload: unknown;
        try {
          payload = JSON.parse(event.data);
        } catch {
          setConnectionStatus("Invalid live message");
          return;
        }
        if (isChatEvent(payload)) {
          queryClient.setQueryData<ChatMessage[]>(demoChatQueryKey, (current) =>
            mergeChatMessages(current, payload),
          );
        }
      };
      socket.onclose = () => {
        setConnectionStatus("Reconnecting");
        if (!stopped) retry = window.setTimeout(connect, 2000);
      };
      socket.onerror = () => socket?.close();
    };
    connect();

    return () => {
      stopped = true;
      if (retry) window.clearTimeout(retry);
      socket?.close();
    };
  }, [latestSeq, queryClient]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const send = async () => {
    const token = localStorage.getItem("token");
    if (!token) { setError("Please sign in to chat."); return; }
    if (!text.trim()) return;
    try {
      const { data } = await apiClient.post<ChatMessage & { type: "chat" }>(
        "/api/matches/demo/chat",
        { text },
      );
      queryClient.setQueryData<ChatMessage[]>(demoChatQueryKey, (current) =>
        mergeChatMessages(current, data),
      );
      setText("");
      setError("");
    } catch (e: unknown) {
      setError(apiErrorMessage(e, "Unable to send message."));
    }
  };
  return (
    <AppLayout>
      <div className="page-heading">
        <div><span className="eyebrow">MATCH ROOM</span><h1>Fan chat</h1></div>
        <span className="scorecards-update">{connectionStatus}</span>
      </div>
      <article className="panel chat-panel">
        <div className="messages" aria-live="polite">
          {messagesQuery.isPending ? <p className="empty">Loading messages…</p>
            : messagesQuery.isError ? <p className="notice">Unable to load chat history.</p>
              : messages.length ? messages.map((message) => (
                <div className="message" key={message.id}>
                  <CircleUser size={28} />
                  <div>
                    <b>{message.user}</b>
                    <p>{message.text}</p>
                    <small>{new Date(message.createdAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</small>
                  </div>
                </div>
              )) : <p className="empty">Be the first fan to send a message.</p>}
          <div ref={messagesEndRef} />
        </div>
        <div className="chat-input">
          <input
            aria-label="Chat message"
            value={text}
            onChange={(event) => setText(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                void send();
              }
            }}
            placeholder="Share the moment…"
          />
          <button className="icon-button" onClick={() => void send()} aria-label="Send message" disabled={!text.trim()}>
            <Send size={19} />
          </button>
        </div>
        {error && <p className="notice">{error}</p>}
      </article>
    </AppLayout>
  );
}

function AskMatch() {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const ask = async () => {
    const token = localStorage.getItem("token");
    if (!token) { setAnswer("Please sign in to ask the match."); return; }
    try {
      const { data } = await apiClient.post("/api/matches/demo/ask", { question });
      setAnswer(data.answer);
    } catch {
      setAnswer("I don't have enough match data to answer that question.");
    }
  };
  return <div className="ask"><input value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Ask about the live match…" /><button className="icon-button" onClick={ask}><Send size={18} /></button>{answer && <p className="answer">{answer}</p>}</div>;
}

function Auth({ mode }: { mode: "login" | "signup" }) {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    try {
      const { data } = await apiClient.post(`/api/auth/${mode}`, { email, password, ...(mode === "signup" ? { name } : {}) });
      setStoredSession(data.token, data.user);
      navigate("/match");
    } catch (e: unknown) {
      setError(apiErrorMessage(e, "Authentication failed."));
    }
  };
  return <AppLayout><section className="auth"><form className="panel" onSubmit={submit}><span className="eyebrow">{mode === "login" ? "WELCOME BACK" : "JOIN THE CROWD"}</span><h1>{mode === "login" ? "Sign in" : "Create account"}</h1>{mode === "signup" && <label>Full name<input value={name} onChange={(e) => setName(e.target.value)} required /></label>}<label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></label><label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} /></label><button className="button" type="submit">{mode === "login" ? "Sign in" : "Create account"}</button>{error && <p className="notice">{error}</p>}<p>{mode === "login" ? "New here?" : "Already a fan?"} <Link to={mode === "login" ? "/signup" : "/login"}>{mode === "login" ? "Create account" : "Sign in"}</Link></p></form></section></AppLayout>;
}

function Profile() {
  const [name, setName] = useState("");
  const [message, setMessage] = useState("");
  const queryClient = useQueryClient();
  const profileQuery = useQuery({
    queryKey: ["profile"],
    queryFn: async () => (await apiClient.get<AuthUser>("/api/auth/me")).data,
  });

  useEffect(() => {
    if (profileQuery.data) setName(profileQuery.data.name);
  }, [profileQuery.data]);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setMessage("");
    try {
      const { data } = await apiClient.patch<AuthUser>("/api/auth/me", { name });
      queryClient.setQueryData(["profile"], data);
      const storedUser = getStoredUser();
      const token = localStorage.getItem("token");
      if (storedUser && token) setStoredSession(token, { ...storedUser, name: data.name });
      setMessage("Profile updated.");
    } catch (error: unknown) {
      setMessage(apiErrorMessage(error, "Unable to update your profile."));
    }
  };

  if (profileQuery.isPending) {
    return <AppLayout><p className="empty">Loading profile…</p></AppLayout>;
  }
  if (profileQuery.isError || !profileQuery.data) {
    return <AppLayout><p className="notice">Unable to load your profile.</p></AppLayout>;
  }
  return (
    <AppLayout>
      <section className="auth">
        <form className="panel" onSubmit={submit}>
          <span className="eyebrow">YOUR ACCOUNT</span>
          <h1>Profile</h1>
          <label>
            Display name
            <input value={name} onChange={(event) => setName(event.target.value)} required maxLength={80} />
          </label>
          <label>
            Email
            <input value={profileQuery.data.email} readOnly />
          </label>
          <button className="button" type="submit" disabled={!name.trim()}>Save profile</button>
          {message && <p className="notice" role="status">{message}</p>}
        </form>
      </section>
    </AppLayout>
  );
}

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated } = useAuth();
  return isAuthenticated ? <>{children}</> : <Navigate to="/login" replace />;
}

type AdminStats = {
  users: number;
  connections: number;
  simulatorRunning: boolean;
};

function AdminRoute({ children }: { children: React.ReactNode }) {
  const { user, isAuthenticated } = useAuth();
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  if (user?.role !== "admin") {
    return <AppLayout><section className="admin-denied panel"><ShieldCheck size={24} /><h1>Admin access required</h1><p>This area is only available to match administrators.</p><Link className="button secondary" to="/match">Back to match</Link></section></AppLayout>;
  }
  return <>{children}</>;
}

function AdminDashboard() {
  const queryClient = useQueryClient();
  const [actionError, setActionError] = useState("");
  const [working, setWorking] = useState(false);
  const stats = useQuery({
    queryKey: ["admin", "stats"],
    queryFn: async () => (await apiClient.get<AdminStats>("/api/admin/stats")).data,
    refetchInterval: 5000,
  });

  const setSimulator = async (action: "start" | "stop") => {
    setWorking(true);
    setActionError("");
    try {
      await apiClient.post(`/api/matches/demo/simulate?action=${action}`);
      await queryClient.invalidateQueries({ queryKey: ["admin", "stats"] });
    } catch (error: unknown) {
      setActionError(apiErrorMessage(error, "Unable to update the simulator."));
    } finally {
      setWorking(false);
    }
  };

  return (
    <AppLayout>
      <section className="admin-page">
        <div className="page-heading">
          <div><span className="eyebrow"><ShieldCheck size={15} /> ADMINISTRATION</span><h1>Match dashboard</h1></div>
          <span className="admin-role-badge">Administrator</span>
        </div>
        {stats.isPending ? <p className="empty">Loading admin status…</p> : stats.isError || !stats.data
          ? <p className="notice" role="alert">Unable to load admin status. Check the backend connection.</p>
          : <>
            <div className="admin-stat-grid">
              <article className="panel admin-stat"><span>Registered fans</span><strong>{stats.data.users}</strong><small>Accounts across this installation</small></article>
              <article className="panel admin-stat"><span>Live connections</span><strong>{stats.data.connections}</strong><small>WebSocket clients on this worker</small></article>
              <article className="panel admin-stat"><span>Simulator</span><strong className={stats.data.simulatorRunning ? "admin-running" : "admin-stopped"}>{stats.data.simulatorRunning ? "Running" : "Stopped"}</strong><small>Demo match scoring engine</small></article>
            </div>
            <article className="panel admin-controls">
              <div><span className="eyebrow">MATCH OPERATIONS</span><h2>Demo simulator</h2><p>Control whether new deliveries are generated for the demo match.</p></div>
              <div className="admin-actions">
                {stats.data.simulatorRunning
                  ? <button className="button secondary" disabled={working} onClick={() => void setSimulator("stop")}>Stop simulator</button>
                  : <button className="button" disabled={working} onClick={() => void setSimulator("start")}>Start simulator</button>}
                <Link className="button secondary" to="/match">View live match</Link>
              </div>
              {actionError && <p className="notice" role="alert">{actionError}</p>}
            </article>
          </>}
      </section>
    </AppLayout>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/match" element={<MatchCentre />} />
      <Route path="/predictions" element={<ProtectedRoute><Predictions /></ProtectedRoute>} />
      <Route path="/leaderboard" element={<Leaderboard />} />
      <Route path="/chat" element={<ProtectedRoute><Chat /></ProtectedRoute>} />
      <Route path="/profile" element={<ProtectedRoute><Profile /></ProtectedRoute>} />
      <Route path="/admin" element={<AdminRoute><AdminDashboard /></AdminRoute>} />
      <Route path="/login" element={<Auth mode="login" />} />
      <Route path="/signup" element={<Auth mode="signup" />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
