import { useEffect, useState } from "react";
import { api, date, dateTime, money } from "../api.js";
import { Badge, Button, Countdown, Empty, ErrorBox, Field, Icon, Link, Loading, PageHeader, Redirect, Stepper, go, useAuth, useForm, useLoad, useRoute, useToast } from "../ui.jsx";
import { TravelerForm } from "./Travelers.jsx";

/** Steps 3–7. State lives in the URL (?hold= → ?quote= → ?booking=) and on the
 *  server, so refreshing the browser resumes exactly where the user was. */
export default function BookingFlow() {
  const { query } = useRoute();
  if (query.booking) return <PayStep id={query.booking} />;
  if (query.quote) return <ReserveStep id={query.quote} />;
  if (query.hold) return <QuoteStep id={query.hold} />;
  return (
    <Empty title="Start from a package" action={<Link to="/" className="btn btn-primary">Go to Discovery</Link>}>
      Pick a package and departure, then hold seats to begin a booking.
    </Empty>
  );
}

function Summary({ dep, seats }) {
  return (
    <div className="trip-summary">
      <div><span>Package</span><strong>{dep.package_title}</strong></div>
      <div><span>Destination</span><strong>{dep.destination_name}</strong></div>
      <div><span>Dates</span><strong>{date(dep.start_date)} – {date(dep.end_date)}</strong></div>
      <div><span>Seats</span><strong>{seats}</strong></div>
    </div>
  );
}

function PriceTable({ q }) {
  return (
    <table className="price-table">
      <tbody>
        <tr><td>{q.seats} × {money(q.unit_price)}</td><td>{money(q.subtotal)}</td></tr>
        {Number(q.discount_amount) > 0 && <tr className="ok-text"><td>Group discount ({Number(q.discount_percent)}%)</td><td>−{money(q.discount_amount)}</td></tr>}
        <tr><td>Taxes and fees</td><td>{money(q.tax_amount)}</td></tr>
        <tr className="total"><td>Total</td><td>{money(q.total)}</td></tr>
      </tbody>
    </table>
  );
}

function QuoteStep({ id }) {
  const { user } = useAuth();
  const toast = useToast();
  const hold = useLoad(() => api.get(`/holds/${id}/`), [id]);
  const [busy, setBusy] = useState(false);
  if (hold.loading) return <Loading />;
  if (hold.error) return <ErrorBox error={hold.error} />;
  const h = hold.data;
  const dep = h.departure_detail;

  async function quote() {
    setBusy(true);
    try {
      const q = await api.post("/quotes/", { hold: h.id });
      toast(`Quote ${q.reference} issued.`);
      go(`/book?quote=${q.id}`);
    } catch (e) {
      toast(e.message, "error");
      hold.reload();
    } finally {
      setBusy(false);
    }
  }
  async function release() {
    await api.post(`/holds/${h.id}/release/`);
    toast("Seats released.");
    go(`/packages/${dep.package}`);
  }

  return (
    <>
      <PageHeader back={`/packages/${dep.package}`} title="Your seats are on hold"
        subtitle={h.owner_username !== user.username ? `Booking for customer ${h.owner_username}. Get a quote before the hold expires.` : "Get a quote before the hold expires."} />
      <Stepper current={3} />
      <div className="detail-grid">
        <section className="panel">
          <Summary dep={dep} seats={h.seats} />
          {h.is_live ? (
            <div className="hold-banner">
              <div>
                <strong>{h.seats} seat{h.seats > 1 ? "s" : ""} reserved for you</strong>
                <p>Other travelers can't take them until the timer runs out.</p>
              </div>
              <Countdown until={h.expires_at} onExpire={hold.reload} />
            </div>
          ) : (
            <div className="alert alert-bad"><Icon name="clock" /><div><strong>This hold has {h.status === "released" ? "been released" : "expired"}</strong><p>Seats went back on sale. Check availability again to continue.</p></div></div>
          )}
          <div className="actions">
            {h.is_live ? (
              <>
                <Button onClick={quote} busy={busy}>Get price quote</Button>
                <Button variant="ghost" onClick={release}>Release seats</Button>
              </>
            ) : <Link className="btn btn-primary" to={`/packages/${dep.package}`}>Check seats again</Link>}
          </div>
        </section>
        <aside className="panel">
          <h2>How pricing works</h2>
          <ul className="plain-list">
            <li>Price per person: {money(dep.unit_price)}</li>
            <li>Groups of 6+ seats get 10% off</li>
            <li>Taxes and fees: 5%</li>
            <li>The quote is valid while your hold lasts</li>
          </ul>
        </aside>
      </div>
    </>
  );
}

function ReserveStep({ id }) {
  const { user } = useAuth();
  const toast = useToast();
  const quote = useLoad(() => api.get(`/quotes/${id}/`), [id]);
  const ownerId = quote.data?.owner;
  const travelers = useLoad(() => (ownerId ? api.list("/travelers/", { owner: ownerId }) : Promise.resolve([])), [ownerId]);
  const [picked, setPicked] = useState([]);
  const [adding, setAdding] = useState(false);
  const f = useForm({
    contact_name: `${user.first_name || ""} ${user.last_name || ""}`.trim(),
    contact_email: user.email || "",
    contact_phone: user.phone || "",
    group_name: "",
    special_requests: "",
  });
  const forCustomer = quote.data && quote.data.owner !== user.id;
  useEffect(() => {
    if (forCustomer) {
      f.setValues((v) => ({ ...v, contact_name: quote.data.owner_name, contact_email: quote.data.owner_email || "", contact_phone: quote.data.owner_phone || "" }));
    }
  }, [forCustomer, quote.data?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (quote.loading) return <Loading />;
  if (quote.error) return <ErrorBox error={quote.error} />;
  const q = quote.data;
  if (q.booking_id) return <Redirect to={`/book?booking=${q.booking_id}`} />;
  const isGroup = q.seats >= 6;
  const live = q.status === "issued";

  const toggle = (tid) =>
    setPicked((p) => (p.includes(tid) ? p.filter((x) => x !== tid) : p.length < q.seats ? [...p, tid] : p));

  function reserve(e) {
    e.preventDefault();
    f.submit(async (v) => {
      const b = await api.post("/bookings/", { ...v, quote: q.id, traveler_ids: picked });
      toast(`Booking ${b.reference} reserved. Pay within 24 hours to confirm.`);
      go(`/book?booking=${b.id}`);
    }, toast);
  }

  return (
    <>
      <PageHeader title={`Quote ${q.reference}`}
        subtitle={`${q.package_title} · ${date(q.start_date)}${forCustomer ? ` · booking for ${q.owner_name}` : ""}`} actions={<Badge value={q.status} />} />
      <Stepper current={4} />
      <div className="detail-grid">
        <form className="panel" onSubmit={reserve}>
          <div className="section-head">
            <h2>Who is travelling?</h2>
            <span className={picked.length === q.seats ? "ok-text" : "muted"}>{picked.length} of {q.seats} selected</span>
          </div>
          {travelers.loading ? <Loading /> : (
            <div className="traveler-pick">
              {travelers.data?.length === 0 && <p className="muted">{forCustomer ? `${q.owner_name} has no traveler profiles yet. Add one for each seat.` : "Add a traveler profile for each seat."}</p>}
              {travelers.data?.map((t) => (
                <label key={t.id} className={`pick ${picked.includes(t.id) ? "on" : ""}`}>
                  <input type="checkbox" checked={picked.includes(t.id)} onChange={() => toggle(t.id)}
                    disabled={!picked.includes(t.id) && picked.length >= q.seats} />
                  <span>
                    <strong>{t.full_name}</strong>
                    <span className="muted">{t.nationality || "—"} · passport {t.passport_number ? "on file" : "missing"}</span>
                  </span>
                  {picked[0] === t.id && <Badge value="info" label="Lead traveler" />}
                </label>
              ))}
              <button type="button" className="pick add" onClick={() => setAdding(true)}>
                <Icon name="plus" /> Add traveler profile
              </button>
            </div>
          )}
          {f.errors.traveler_ids && <p className="field-error">{f.errors.traveler_ids}</p>}

          <h2 className="mt">Booking contact</h2>
          <div className="grid-2">
            <Field label="Contact name" error={f.errors.contact_name}><input required {...f.bind("contact_name")} /></Field>
            <Field label="Contact email" error={f.errors.contact_email}><input type="email" required {...f.bind("contact_email")} /></Field>
            <Field label="Phone" error={f.errors.contact_phone}><input {...f.bind("contact_phone")} /></Field>
            {isGroup && <Field label="Group name" error={f.errors.group_name} hint="Required for group reservations"><input required {...f.bind("group_name")} /></Field>}
          </div>
          <Field label="Special requests" error={f.errors.special_requests}><textarea rows={2} {...f.bind("special_requests")} /></Field>
          {f.errors.quote && <p className="field-error">{f.errors.quote}</p>}
          <div className="actions">
            <Button type="submit" busy={f.busy} disabled={!live || picked.length !== q.seats}>Reserve booking</Button>
            {!live && <span className="bad-text">This quote is {q.status}. <Link to={`/packages/${q.package_id}`}>Start again</Link></span>}
          </div>
        </form>
        <aside className="stack">
          <section className="panel panel-accent">
            <h2>Price quote</h2>
            <PriceTable q={q} />
            {live && <p className="small">Valid until {dateTime(q.valid_until)} <Countdown until={q.valid_until} onExpire={quote.reload} /></p>}
          </section>
          {isGroup && <section className="panel"><h2>Group reservation</h2><p className="small">This booking has {q.seats} seats, so it is handled as a group: 10% discount, a group name and one lead traveler.</p></section>}
        </aside>
      </div>
      {adding && (
        <TravelerForm owner={q.owner} onClose={() => setAdding(false)} onSaved={(t) => { setAdding(false); travelers.reload(); toggle(t.id); }} />
      )}
    </>
  );
}

function PayStep({ id }) {
  const toast = useToast();
  const booking = useLoad(() => api.get(`/bookings/${id}/`), [id]);
  const [method, setMethod] = useState("mobile_money");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState(null);

  if (booking.loading) return <Loading />;
  if (booking.error) return <ErrorBox error={booking.error} />;
  const b = booking.data;

  async function pay(outcome) {
    setBusy(true);
    setFailure(null);
    try {
      const r = await api.post(`/bookings/${b.id}/pay/`, { method, outcome });
      if (r.payment.status === "failed") {
        setFailure(r.payment);
        toast("Payment declined (simulated). Nothing was charged.", "error");
      } else {
        toast(`Payment ${r.payment.reference} succeeded. Itinerary confirmed.`);
      }
      booking.setData(r.booking);
    } catch (e) {
      toast(e.message, "error");
    } finally {
      setBusy(false);
    }
  }

  if (b.status === "confirmed" || b.status === "completed") {
    return (
      <>
        <PageHeader title="You're booked" subtitle={`${b.package_title} · ${date(b.start_date)} – ${date(b.end_date)}`} />
        <Stepper current={7} />
        <section className="panel confirm-card">
          <img src="/omniteckno-mark.png" alt="" width="64" height="64" />
          <div>
            <p className="muted">Itinerary confirmation code</p>
            <p className="code-big">{b.itinerary_code}</p>
            <p>Booking {b.reference} is confirmed and paid ({money(b.amount_paid)}). Upload travel documents before departure.</p>
            <div className="actions">
              <Link className="btn btn-primary" to={`/itineraries/${b.itinerary_id}`}>View itinerary</Link>
              <Link className="btn btn-ghost" to={`/bookings/${b.id}`}>Booking & documents</Link>
            </div>
          </div>
        </section>
      </>
    );
  }
  if (b.status !== "reserved") {
    return (
      <>
        <PageHeader title={`Booking ${b.reference}`} />
        <Empty title={`This booking is ${b.status}`} action={<Link className="btn btn-primary" to={`/bookings/${b.id}`}>Open booking</Link>}>
          {b.cancellation_reason}
        </Empty>
      </>
    );
  }

  return (
    <>
      <PageHeader title={`Pay for ${b.reference}`} subtitle={`${b.package_title} · ${b.seats} seat${b.seats > 1 ? "s" : ""}`} actions={<Badge value={b.status} label="Reserved" />} />
      <Stepper current={5} />
      <div className="detail-grid">
        <section className="panel">
          <div className="notice">
            <Icon name="shield" />
            <p>This is a <strong>simulated payment</strong>. No real card or account details are collected and no money moves.</p>
          </div>
          <h2>Payment method</h2>
          <div className="method-grid" role="radiogroup" aria-label="Payment method">
            {[["mobile_money", "Mobile money"], ["card", "Card"], ["bank_transfer", "Bank transfer"]].map(([v, l]) => (
              <label key={v} className={`method ${method === v ? "on" : ""}`}>
                <input type="radio" name="method" value={v} checked={method === v} onChange={() => setMethod(v)} />
                <Icon name={v === "card" ? "card" : v === "mobile_money" ? "ticket" : "globe"} /> {l}
              </label>
            ))}
          </div>
          {failure && (
            <div className="alert alert-bad" role="alert"><Icon name="alert" /><div><strong>Payment {failure.reference} declined</strong><p>{failure.failure_reason} The booking stays reserved. Try again.</p></div></div>
          )}
          <div className="actions">
            <Button busy={busy} onClick={() => pay("success")}>Pay {money(b.balance_due)}</Button>
            <Button variant="ghost" disabled={busy} onClick={() => pay("fail")}>Simulate a declined payment</Button>
          </div>
          <p className="small muted">Pay by {dateTime(b.payment_due_at)}. Unpaid reservations are released automatically after that.</p>
        </section>
        <aside className="panel panel-accent">
          <h2>Order</h2>
          <div className="trip-summary one-col">
            <div><span>Booking</span><strong>{b.reference}</strong></div>
            <div><span>Travelers</span><strong>{b.travelers.map((t) => t.traveler_name).join(", ")}</strong></div>
            {b.is_group && <div><span>Group</span><strong>{b.group_name}</strong></div>}
            <div><span>Amount due</span><strong className="big">{money(b.balance_due)}</strong></div>
          </div>
        </aside>
      </div>
    </>
  );
}
