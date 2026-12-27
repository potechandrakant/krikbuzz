import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  LabelList,
  Line,
  LineChart,
  ReferenceDot,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

type MatchAnalyticsData = {
  teamA: string;
  teamB: string;
  scorecards: Array<{
    battingTeam: string;
    oversSummary: Array<{ over: number; runs: number; total: number }>;
    fallOfWickets: Array<{ wicket: number; score: number; batter: string; over: string }>;
  }>;
};

export default function MatchAnalytics({ match }: { match: MatchAnalyticsData }) {
  const teamAInnings = [...match.scorecards].reverse().find((innings) => innings.battingTeam === match.teamA);
  const teamBInnings = [...match.scorecards].reverse().find((innings) => innings.battingTeam === match.teamB);
  const maxOvers = Math.max(teamAInnings?.oversSummary.length || 0, teamBInnings?.oversSummary.length || 0);
  const overChartData = Array.from({ length: maxOvers }, (_, index) => {
    const over = index + 1;
    const teamAOver = teamAInnings?.oversSummary.find((item) => item.over === over);
    const teamBOver = teamBInnings?.oversSummary.find((item) => item.over === over);
    return {
      over,
      teamARuns: teamAOver?.runs ?? 0,
      teamBRuns: teamBOver?.runs ?? 0,
      teamAWickets: wicketsInOver(teamAInnings, over),
      teamBWickets: wicketsInOver(teamBInnings, over),
    };
  });
  const progressionData = [
    {
      over: 0,
      teamATotal: teamAInnings ? 0 : null,
      teamBTotal: teamBInnings ? 0 : null,
    },
    ...overChartData.map(({ over }) => ({
      over,
      teamATotal: teamAInnings?.oversSummary.find((item) => item.over === over)?.total ?? null,
      teamBTotal: teamBInnings?.oversSummary.find((item) => item.over === over)?.total ?? null,
    })),
  ];
  const wicketPosition = (fall: { over: string }) => {
    const [over, ball] = fall.over.split(".").map(Number);
    return Number.isInteger(over) && over > 0 && Number.isInteger(ball) && ball > 0 && ball <= 6
      ? over - 1 + ball / 6
      : null;
  };
  function wicketsInOver(innings: typeof teamAInnings, over: number) {
    return innings?.fallOfWickets.filter((fall) => Number(fall.over.split(".")[0]) === over).length ?? 0;
  }
  const wicketEvents = (innings: typeof teamAInnings) => innings?.fallOfWickets ?? [];
  const wicketLabel = (value: unknown) => {
    const count = Number(value);
    return count > 1 ? `W×${count}` : count === 1 ? "W" : "";
  };

  return (
    <section className="analytics">
      <div className="scorecards-heading">
        <div><span className="eyebrow">MATCH INSIGHTS</span><h2>Score analytics</h2></div>
        <span className="scorecards-update">Over-by-over comparison</span>
      </div>
      {overChartData.length ? (
        <div className="analytics-grid">
          <article className="panel chart-panel">
            <h3>Run progression</h3>
            <p>Cumulative runs by over · W marks the wicket ball</p>
            <div className="chart">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={progressionData} margin={{ top: 8, right: 16, bottom: 4, left: -12 }}>
                  <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="4 4" />
                  <XAxis
                    type="number"
                    dataKey="over"
                    domain={[0, maxOvers]}
                    ticks={Array.from({ length: maxOvers + 1 }, (_, index) => index)}
                    tickFormatter={(over: number) => over === 0 ? "Start" : `${over} ov`}
                    stroke="var(--muted)"
                  />
                  <YAxis allowDecimals={false} stroke="var(--muted)" />
                  <Tooltip
                    labelFormatter={(over) => over === 0 ? "Start" : `${over} overs`}
                    contentStyle={{ background: "var(--panel)", borderColor: "var(--chart-grid)", borderRadius: 10, color: "var(--text)" }}
                  />
                  <Legend />
                  {teamAInnings && <Line type="monotone" name={match.teamA} dataKey="teamATotal" stroke="#16a34a" strokeWidth={3} dot={false} connectNulls />}
                  {teamBInnings && <Line type="monotone" name={match.teamB} dataKey="teamBTotal" stroke="#facc15" strokeWidth={3} dot={false} connectNulls />}
                  {teamAInnings?.fallOfWickets.map((fall) => {
                    const position = wicketPosition(fall);
                    return position === null ? null : (
                      <ReferenceDot
                        key={`${match.teamA}-${fall.wicket}-${fall.over}`}
                        x={position}
                        y={fall.score}
                        r={7}
                        fill="#16a34a"
                        stroke="var(--panel)"
                        strokeWidth={2}
                        label={{ value: "W", fill: "#fff", fontSize: 9, fontWeight: 800 }}
                      />
                    );
                  })}
                  {teamBInnings?.fallOfWickets.map((fall) => {
                    const position = wicketPosition(fall);
                    return position === null ? null : (
                      <ReferenceDot
                        key={`${match.teamB}-${fall.wicket}-${fall.over}`}
                        x={position}
                        y={fall.score}
                        r={7}
                        fill="#ca8a04"
                        stroke="var(--panel)"
                        strokeWidth={2}
                        label={{ value: "W", fill: "#fff", fontSize: 9, fontWeight: 800 }}
                      />
                    );
                  })}
                </LineChart>
              </ResponsiveContainer>
            </div>
          </article>
          <article className="panel chart-panel">
            <h3>Runs per over</h3>
            <p>W marks a wicket in that team’s over · exact balls are listed below</p>
            <div className="chart chart-overflow">
              <div className="chart-canvas">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={overChartData} margin={{ top: 8, right: 8, bottom: 4, left: -12 }}>
                  <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="4 4" vertical={false} />
                  <XAxis dataKey="over" tickFormatter={(over: number) => `O${over}`} stroke="var(--muted)" />
                  <YAxis allowDecimals={false} stroke="var(--muted)" />
                  <Tooltip
                    labelFormatter={(over) => `Over ${over}`}
                    contentStyle={{ background: "var(--panel)", borderColor: "var(--chart-grid)", borderRadius: 10, color: "var(--text)" }}
                  />
                  <Legend />
                  {teamAInnings && (
                    <Bar name={match.teamA} dataKey="teamARuns" fill="#16a34a" radius={[4, 4, 0, 0]}>
                      <LabelList
                        dataKey="teamAWickets"
                        position="top"
                        fill="#16a34a"
                        fontSize={11}
                        fontWeight={800}
                        formatter={wicketLabel}
                      />
                    </Bar>
                  )}
                  {teamBInnings && (
                    <Bar name={match.teamB} dataKey="teamBRuns" fill="#facc15" radius={[4, 4, 0, 0]}>
                      <LabelList
                        dataKey="teamBWickets"
                        position="top"
                        fill="#ca8a04"
                        fontSize={11}
                        fontWeight={800}
                        formatter={wicketLabel}
                      />
                    </Bar>
                  )}
                </BarChart>
              </ResponsiveContainer>
              </div>
            </div>
          </article>
          <article className="panel wicket-timeline-panel">
            <div className="wicket-timeline">
              <strong>Wicket timeline</strong>
              {[{ team: match.teamA, innings: teamAInnings, tone: "team-a" }, { team: match.teamB, innings: teamBInnings, tone: "team-b" }].map(({ team, innings, tone }) => (
                <div className="wicket-team-events" key={team}>
                  <span className={`wicket-team-name ${tone}`}>{team}</span>
                  <div className="wicket-events">
                    {wicketEvents(innings).length
                      ? wicketEvents(innings).map((fall) => (
                        <span
                          className={`wicket-event ${tone}`}
                          key={`${fall.wicket}-${fall.over}`}
                          title={`${team}: wicket ${fall.wicket}, over ${fall.over}, ${fall.score} runs`}
                        >
                          <b>W{fall.wicket}</b>
                          <strong>{fall.over}</strong>
                          <small>{fall.batter} · {fall.score}/{fall.wicket}</small>
                        </span>
                      ))
                      : <span className="scorecard-empty">No wickets yet</span>}
                  </div>
                </div>
              ))}
            </div>
          </article>
        </div>
      ) : <article className="panel chart-empty">Analytics will appear after the first delivery.</article>}
    </section>
  );
}
