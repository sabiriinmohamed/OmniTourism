import { useState } from "react";
import { api, date, money } from "../api.js";
import { Badge, Button, Empty, ErrorBox, Field, Icon, Loading, PageHeader, PlacePhoto, SeatMeter, Stepper, can, go, useAuth, useLoad, useToast } from "../ui.jsx";

export default function PackageDetail({ id }) {
  const { user } = useAuth();
  const toast = useToast();
  const pkg = useLoad(() => api.get(`/packages/${id}/`), [id]);
  const [selected, setSelected] = useState(null);
  const [seats, setSeats] = useState(2);
  const [check, setCheck] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const canBook = can(user, "traveler", "agent", "admin");
  const staff = can(user, "agent", "admin");
  const customers = useLoad(() => (staff ? api.list("/customers/", { ordering: "first_name" }) : Promise.resolve([])), [staff]);
  const [bookFor, setBookFor] = useState("");

  if (pkg.loading) return <Loading />;
  if (pkg.error) return <ErrorBox error={pkg.error} onRetry={pkg.reload} />;
  const p = pkg.data;
  const dep = p.departures.find((d) => d.id === selected) || null;

  async function checkSeats() {
    setErr(null);
    setBusy(true);
    try {
      const r = await api.get(`/departures/${dep.id}/availability/`, { seats });
      setCheck(r);
      pkg.setData({ ...p, departures: p.departures.map((d) => (d.id === r.id ? { ...d, ...r } : d)) });
    } catch (e) {
      setErr(e);
    } finally {
      setBusy(false);
    }
  }

  async function hold() {
    setErr(null);
    setBusy(true);
    try {
      const h = await api.post("/holds/", { departure: dep.id, seats: Number(seats), on_behalf_of: bookFor || undefined });
      toast(`${h.seats} seat${h.seats > 1 ? "s" : ""} held for 15 minutes${h.owner_username !== user.username ? ` for ${h.owner_username}` : ""}.`);
      go(`/book?hold=${h.id}`);
    } catch (e) {
      setErr(e);
      toast(e.message, "error");
      checkSeats();
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader back="/" title={p.title} subtitle={`${p.destination_name}, ${p.destination_country} · ${p.duration_days} days · ${p.code}`}
        actions={<Badge value={p.status} />} />
      {can(user, "traveler") && <Stepper current={dep ? 2 : 1} />}

      <PlacePhoto src={p.image_url || p.destination_image_url} alt={`${p.title}, ${p.destination_name}, ${p.destination_country}`} className="detail-hero" />

      <div className="detail-grid">
        <div className="stack">
          <section className="panel">
            <h2>About this trip</h2>
            <p>{p.summary}</p>
            {p.inclusions && (
              <>
                <h3>Included</h3>
                <ul className="tick-list">
                  {p.inclusions.split(",").map((s) => <li key={s}><Icon name="check" size={15} /> {s.trim()[0].toUpperCase() + s.trim().slice(1)}</li>)}
                </ul>
              </>
            )}
          </section>

          <section className="panel">
            <h2>Day by day</h2>
            {!p.itinerary ? <p className="muted">The itinerary for this package is being finalised.</p> : (
              <ol className="timeline">
                {Object.entries(groupByDay(p.itinerary.items)).map(([day, items]) => (
                  <li key={day}>
                    <span className="tl-day">Day {day}</span>
                    <div>
                      {items.map((it) => (
                        <div key={it.id} className="tl-item">
                          <strong>{it.start_time ? `${it.start_time.slice(0, 5)} · ` : ""}{it.title}</strong>
                          <span className="muted">{it.kind_label}{it.location ? ` · ${it.location}` : ""}</span>
                        </div>
                      ))}
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </section>

          <section className="panel">
            <h2>Cancellation policy: {p.cancellation_policy_name}</h2>
            <table className="table compact">
              <thead><tr><th>Cancelled</th><th>Fee</th></tr></thead>
              <tbody>
                {p.cancellation_policy_tiers.map((t, i, arr) => (
                  <tr key={t.min_days}>
                    <td>{i === 0 ? `${t.min_days}+ days before departure` : `${t.min_days}–${arr[i - 1].min_days - 1} days before`}</td>
                    <td>{Number(t.fee_percent) === 0 ? "Free" : `${t.fee_percent}% of trip price`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="muted small">Unpaid reservations can be released at no cost.</p>
          </section>
        </div>

        <aside className="stack sticky">
          <section className="panel panel-accent">
            <div className="price-line"><strong>{money(p.base_price)}</strong><span>per person</span></div>
            <h2>Choose a departure</h2>
            {p.departures.length === 0 ? (
              <Empty title="No upcoming departures">Check back soon or ask an agent.</Empty>
            ) : (
              <div className="dep-list" role="radiogroup" aria-label="Departures">
                {p.departures.map((d) => (
                  <button key={d.id} role="radio" aria-checked={selected === d.id} disabled={d.status !== "open"}
                    className={`dep-option ${selected === d.id ? "selected" : ""}`}
                    onClick={() => { setSelected(d.id); setCheck(null); setErr(null); }}>
                    <div className="dep-when">
                      <strong>{date(d.start_date)}</strong>
                      <span>to {date(d.end_date, { day: "numeric", month: "short" })}</span>
                    </div>
                    <div className="dep-right">
                      <Badge value={d.status === "open" ? d.availability_label : d.status} label={d.status === "open" ? `${d.available_seats} left` : undefined} />
                      {d.price_override && <span className="small">{money(d.unit_price)}</span>}
                    </div>
                  </button>
                ))}
              </div>
            )}
          </section>

          {dep && (
            <section className="panel">
              <h2>Check seats</h2>
              <SeatMeter capacity={dep.capacity} booked={dep.seats_booked} held={dep.held_seats} />
              {canBook ? (
                <>
                  {staff && (
                    <Field label="Booking for" error={err?.fields?.on_behalf_of} hint="The booking will appear in this customer's account, with you as the agent.">
                      <select value={bookFor} onChange={(e) => setBookFor(e.target.value)}>
                        <option value="">Agency account (you)</option>
                        {customers.data?.map((c) => (
                          <option key={c.id} value={c.id}>{c.first_name || c.last_name ? `${c.first_name} ${c.last_name}` : c.username} · {c.email || c.username}</option>
                        ))}
                      </select>
                    </Field>
                  )}
                  <div className="row-end">
                    <Field label="Travelers" error={err?.fields?.seats}>
                      <input type="number" min="1" max="40" value={seats} onChange={(e) => { setSeats(e.target.value); setCheck(null); }} />
                    </Field>
                    <Button variant="ghost" onClick={checkSeats} busy={busy && !check}>Check</Button>
                  </div>
                  {check && (
                    <p className={check.can_book ? "ok-text" : "bad-text"} role="status">
                      {check.can_book
                        ? `${seats} seat${seats > 1 ? "s are" : " is"} available. Hold them for 15 minutes while you get a quote.`
                        : `Only ${check.available_seats} seat${check.available_seats === 1 ? "" : "s"} left on this date.`}
                    </p>
                  )}
                  {err && !err.fields?.seats && <p className="bad-text">{err.message}</p>}
                  <Button className="btn-block" icon="clock" busy={busy && !!check} disabled={!check?.can_book} onClick={hold}>
                    Hold {seats} seat{seats > 1 ? "s" : ""} and get a quote
                  </Button>
                  {Number(seats) >= 6 && <p className="small muted">Groups of 6 or more get 10% off and need a group name.</p>}
                </>
              ) : <p className="muted">Suppliers can view availability but not book.</p>}
            </section>
          )}
        </aside>
      </div>
    </>
  );
}

function groupByDay(items) {
  return items.reduce((acc, it) => ((acc[it.day_number] ||= []).push(it), acc), {});
}
