import { useState } from "react";
import { api, date, money } from "../api.js";
import { Badge, Empty, ErrorBox, Link, Loading, PageHeader, Stat, can, useAuth, useLoad } from "../ui.jsx";

const iso = (d) => d.toISOString().slice(0, 10);
const daysAgo = (n) => { const d = new Date(); d.setDate(d.getDate() - n); return iso(d); };

export default function Reports() {
  const { user } = useAuth();
  const [range, setRange] = useState("all");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [dest, setDest] = useState("");
  const dests = useLoad(() => api.list("/destinations/", { ordering: "name" }), []);
  const params = { from: from || undefined, to: to || undefined, destination: dest || undefined };
  const r = useLoad(() => api.get("/reports/summary/", params), [from, to, dest]);
  function preset(v) {
    setRange(v);
    if (v === "all") { setFrom(""); setTo(""); }
    else if (v !== "custom") { setFrom(daysAgo(Number(v) - 1)); setTo(iso(new Date())); }
  }
  const filters = (
    <div className="filters">
      <select value={range} onChange={(e) => preset(e.target.value)} aria-label="Period">
        <option value="all">All time</option>
        <option value="7">Last 7 days</option>
        <option value="30">Last 30 days</option>
        <option value="90">Last 90 days</option>
        <option value="custom">Custom dates</option>
      </select>
      {range === "custom" && <>
        <label className="inline-date">From <input type="date" value={from} max={to || undefined} onChange={(e) => setFrom(e.target.value)} /></label>
        <label className="inline-date">To <input type="date" value={to} min={from || undefined} onChange={(e) => setTo(e.target.value)} /></label>
      </>}
      <select value={dest} onChange={(e) => setDest(e.target.value)} aria-label="Destination">
        <option value="">All destinations</option>
        {dests.data?.map((x) => <option key={x.id} value={x.id}>{x.name}, {x.country}</option>)}
      </select>
    </div>
  );
  if (r.loading && !r.data) return <Loading />;
  if (r.error) return <><PageHeader title="Reports" />{filters}<ErrorBox error={r.error} onRetry={r.reload} /></>;
  const d = r.data;

  if (d.scope === "supplier") {
    return (
      <>
        <PageHeader title="Reports" subtitle="Your service requests at a glance." />
        <div className="stats">
          {Object.entries(d.assignments_by_status).map(([k, v]) => <Stat key={k} label={k[0].toUpperCase() + k.slice(1)} value={v} />)}
          <Stat label="Confirmed value" value={money(d.confirmed_value)} />
        </div>
        <Link to="/supplier" className="btn btn-primary">Open supplier portal</Link>
      </>
    );
  }

  const t = d.totals;
  const staff = can(user, "agent", "admin");
  const statusRows = [["reserved", t.reserved], ["confirmed", t.confirmed], ["completed", t.completed], ["cancelled", t.cancelled]];
  const maxStatus = Math.max(1, ...statusRows.map((x) => x[1]));
  const maxRev = Math.max(1, ...d.top_destinations.map((x) => Number(x.revenue)));

  return (
    <>
      <PageHeader title="Reports" subtitle={staff ? "Live business figures from saved bookings, payments and inventory." : "Your bookings and spending."}
        actions={<button className="btn btn-ghost" onClick={r.reload}>Refresh</button>} />
      {filters}
      <p className="small muted report-scope">Showing bookings made {from || to ? `${from ? `from ${date(from)}` : ""} ${to ? `to ${date(to)}` : ""}` : "at any time"}{dest ? ` for ${dests.data?.find((x) => String(x.id) === String(dest))?.name}` : " across all destinations"}.</p>
      <div className="stats">
        <Stat label="Bookings" value={t.bookings} note={`${t.group_bookings} group reservations`} />
        <Stat label="Seats sold" value={t.seats_sold} />
        <Stat label="Collected" value={money(t.revenue_collected)} note={`Net ${money(t.net_revenue)} after refunds`} />
        <Stat label="Awaiting payment" value={money(t.outstanding_balance)} note={`${t.reserved} reservations`} tone="warn" />
        <Stat label="Cancellation fees" value={money(t.cancellation_fees)} note={`Refunded ${money(t.refunds_paid)}`} />
        <Stat label="Documents" value={`${t.documents_pending_review} to review`} note={`${t.documents_missing} missing or rejected`} tone="info" />
      </div>

      <div className="grid-2 gap-lg">
        <section className="panel">
          <h2>Bookings by status</h2>
          <div className="bars">
            {statusRows.map(([k, v]) => (
              <div key={k} className="bar-row">
                <Badge value={k} />
                <div className="bar"><span className={`fill fill-${k}`} style={{ width: `${(100 * v) / maxStatus}%` }} /></div>
                <strong>{v}</strong>
              </div>
            ))}
          </div>
        </section>
        <section className="panel">
          <h2>Top destinations by revenue</h2>
          {d.top_destinations.length === 0 ? <p className="muted">No bookings yet.</p> : (
            <div className="bars">
              {d.top_destinations.map((x) => (
                <div key={x.destination} className="bar-row wide">
                  <span className="bar-label">{x.destination}</span>
                  <div className="bar"><span className="fill" style={{ width: `${(100 * Number(x.revenue)) / maxRev}%` }} /></div>
                  <strong>{money(x.revenue)}</strong>
                  <span className="small muted">{x.seats} seats</span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className="panel">
        <h2>Bookings per day</h2>
        <DailyChart rows={d.daily_bookings} from={d.filters.chart_from} to={d.filters.chart_to} />
      </section>

      {staff && d.occupancy && (
        <section className="panel">
          <h2>Upcoming departure occupancy</h2>
          {d.occupancy.length === 0 ? <Empty title="No upcoming departures" /> : (
            <div className="table-wrap">
              <table className="table compact">
                <thead><tr><th>Departure</th><th>Package</th><th>Occupancy</th><th>Booked</th><th>Held</th><th>Free</th></tr></thead>
                <tbody>{d.occupancy.map((o) => (
                  <tr key={o.id}>
                    <td>{date(o.start_date)}</td>
                    <td>{o.package}<div className="small muted">{o.code}</div></td>
                    <td><div className="bar slim"><span className="fill" style={{ width: `${o.occupancy_percent}%` }} /></div><span className="small">{o.occupancy_percent}%</span></td>
                    <td>{o.booked}/{o.capacity}</td><td>{o.held}</td><td>{o.available}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </>
  );
}

function DailyChart({ rows, from, to }) {
  const days = [];
  const map = Object.fromEntries(rows.map((r) => [r.date, r]));
  for (let dt = new Date(`${from}T00:00:00`); iso(dt) <= to; dt.setDate(dt.getDate() + 1)) {
    const k = iso(dt);
    days.push({ k, n: map[k]?.count || 0, rev: map[k]?.revenue || 0 });
  }
  const max = Math.max(1, ...days.map((x) => x.n));
  const W = 600, H = 140, bw = W / days.length;
  if (!rows.length) return <p className="muted">No bookings between {date(from)} and {date(to)}.</p>;
  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${H + 18}`} role="img" aria-label={`Bookings per day from ${from} to ${to}`}>
        {days.map((x, i) => (
          <g key={x.k}>
            <rect x={i * bw + 2} y={H - (H * x.n) / max} width={bw - 4} height={(H * x.n) / max} rx="2" className={x.n ? "col" : "col zero"}>
              <title>{`${x.k}: ${x.n} booking(s), ${money(x.rev)}`}</title>
            </rect>
            {i % Math.max(1, Math.round(days.length / 5)) === 0 && <text x={i * bw + bw / 2} y={H + 14} textAnchor="middle">{date(x.k, { day: "numeric", month: "short" })}</text>}
          </g>
        ))}
        <line x1="0" x2={W} y1={H} y2={H} className="axis" />
      </svg>
      <figcaption className="small muted">Peak {max} booking{max === 1 ? "" : "s"} per day. Hover a bar for details.</figcaption>
    </figure>
  );
}
