import { useState } from "react";
import { api, date, dateTime, money } from "../api.js";
import {
  Badge, Button, Confirm, Empty, ErrorBox, Field, Icon, Link, Loading, Modal, PageHeader, Pagination, SearchBar, Tabs,
  can, go, useAuth, useForm, useLoad, usePaged, useRoute, useToast,
} from "../ui.jsx";

export default function Bookings() {
  const { user } = useAuth();
  const { query } = useRoute();
  const tab = query.tab || "bookings";
  const staff = can(user, "agent", "admin");
  return (
    <>
      <PageHeader
        title={staff ? "Bookings" : "My bookings"}
        subtitle={staff ? "Booking requests, group reservations, quotes, payments and travel documents." : "Your reservations, quotes, payments and travel documents."}
        actions={<Link to="/" className="btn btn-primary"><Icon name="plus" size={16} /> New booking</Link>}
      />
      <Tabs value={tab} onChange={(t) => go(`/bookings?tab=${t}`)} tabs={[
        { id: "bookings", label: "Bookings" },
        { id: "quotes", label: "Price quotes" },
        { id: "payments", label: "Payments" },
        { id: "documents", label: "Travel documents" },
      ]} />
      {tab === "bookings" && <BookingList staff={staff} />}
      {tab === "quotes" && <QuoteList staff={staff} />}
      {tab === "payments" && <PaymentList staff={staff} />}
      {tab === "documents" && <DocumentList staff={staff} />}
    </>
  );
}

function BookingList({ staff }) {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [group, setGroup] = useState("");
  const list = usePaged("/bookings/", { search, status, is_group: group, ordering: "-created_at" });
  return (
    <>
      <SearchBar value={search} onChange={setSearch} placeholder="Search reference, contact, group or package">
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
          <option value="">All statuses</option>
          <option value="reserved">Reserved (awaiting payment)</option>
          <option value="confirmed">Confirmed</option>
          <option value="cancelled">Cancelled</option>
          <option value="completed">Completed</option>
        </select>
        <select value={group} onChange={(e) => setGroup(e.target.value)} aria-label="Type">
          <option value="">Individual & group</option>
          <option value="true">Group reservations</option>
          <option value="false">Individual</option>
        </select>
      </SearchBar>
      <ErrorBox error={list.error} onRetry={list.reload} />
      {list.loading ? <Loading /> : list.data.results.length === 0 ? (
        <Empty title={search || status || group ? "No bookings match these filters" : "No bookings yet"}
          action={<Link to="/" className="btn btn-primary">Find a trip</Link>}>
          {search || status || group ? "Clear the filters to see everything." : "Pick a package to make your first booking."}
        </Empty>
      ) : <BookingTable rows={list.data.results} staff={staff} />}
      <Pagination page={list.page} count={list.data.count} onPage={list.setPage} />
    </>
  );
}

function QuoteList({ staff }) {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const list = usePaged("/quotes/", { search, status, ordering: "-created_at" });
  return (
    <>
      <SearchBar value={search} onChange={setSearch} placeholder="Search quote reference or package">
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
          <option value="">All statuses</option>
          <option value="issued">Issued (open)</option>
          <option value="accepted">Accepted (booked)</option>
          <option value="expired">Expired</option>
          <option value="cancelled">Cancelled</option>
        </select>
      </SearchBar>
      <ErrorBox error={list.error} onRetry={list.reload} />
      {list.loading ? <Loading /> : list.data.results.length === 0 ? (
        <Empty title="No quotes found">Quotes are created when you hold seats and ask for a price.</Empty>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Quote</th><th>Trip</th><th>Departs</th><th>Seats</th>{staff && <th>Customer</th>}<th>Total</th><th>Valid until</th><th>Status</th><th /></tr></thead>
            <tbody>{list.data.results.map((q) => (
              <tr key={q.id}>
                <td className="ref">{q.reference}</td>
                <td>{q.package_title}<div className="small muted">{q.destination_name}</div></td>
                <td>{date(q.start_date)}</td>
                <td>{q.seats}{Number(q.discount_amount) > 0 && <div className="small ok-text">−{Number(q.discount_percent)}% group</div>}</td>
                {staff && <td>{q.owner_username}</td>}
                <td>{money(q.total)}</td>
                <td>{dateTime(q.valid_until)}</td>
                <td><Badge value={q.status} /></td>
                <td className="row-actions">
                  {q.booking_id ? <Link className="btn btn-ghost" to={`/bookings/${q.booking_id}`}>Booking</Link>
                    : q.status === "issued" ? <Link className="btn btn-ghost" to={`/book?quote=${q.id}`}>Continue</Link> : null}
                </td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <Pagination page={list.page} count={list.data.count} onPage={list.setPage} />
    </>
  );
}

function PaymentList({ staff }) {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [kind, setKind] = useState("");
  const [method, setMethod] = useState("");
  const list = usePaged("/payments/", { search, status, kind, method, ordering: "-created_at" });
  return (
    <>
      <SearchBar value={search} onChange={setSearch} placeholder="Search payment or booking reference">
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
          <option value="">All statuses</option>
          <option value="succeeded">Succeeded</option>
          <option value="failed">Failed</option>
          <option value="pending">Pending</option>
        </select>
        <select value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Type">
          <option value="">Charges & refunds</option>
          <option value="charge">Charges</option>
          <option value="refund">Refunds</option>
        </select>
        <select value={method} onChange={(e) => setMethod(e.target.value)} aria-label="Method">
          <option value="">All methods</option>
          <option value="mobile_money">Mobile money</option>
          <option value="card">Card</option>
          <option value="bank_transfer">Bank transfer</option>
        </select>
      </SearchBar>
      <p className="small muted">All payments are simulated — no real money or card details are used.</p>
      <ErrorBox error={list.error} onRetry={list.reload} />
      {list.loading ? <Loading /> : list.data.results.length === 0 ? (
        <Empty title="No payments found">Payments and refunds appear here after checkout or cancellation.</Empty>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Payment</th><th>Booking</th><th>Type</th><th>Method</th><th>Amount</th><th>Status</th><th>When</th></tr></thead>
            <tbody>{list.data.results.map((p) => (
              <tr key={p.id}>
                <td className="ref">{p.reference}</td>
                <td><Link className="ref" to={`/bookings/${p.booking}`}>{p.booking_reference}</Link></td>
                <td>{p.kind === "refund" ? "Refund" : "Charge"}</td>
                <td>{p.method_label}</td>
                <td>{p.kind === "refund" ? "−" : ""}{money(p.amount)}</td>
                <td><Badge value={p.status} />{p.failure_reason && <div className="small muted">{p.failure_reason}</div>}</td>
                <td>{dateTime(p.created_at)}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <Pagination page={list.page} count={list.data.count} onPage={list.setPage} />
    </>
  );
}

function DocumentList({ staff }) {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState(staff ? "submitted" : "");
  const [docType, setDocType] = useState("");
  const list = usePaged("/documents/", { search, status, doc_type: docType, ordering: "-updated_at" });
  return (
    <>
      <SearchBar value={search} onChange={setSearch} placeholder="Search booking reference, traveler or document number">
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
          <option value="">All statuses</option>
          <option value="missing">Missing</option>
          <option value="submitted">Submitted (to review)</option>
          <option value="verified">Verified</option>
          <option value="rejected">Rejected</option>
        </select>
        <select value={docType} onChange={(e) => setDocType(e.target.value)} aria-label="Document type">
          <option value="">All document types</option>
          {[["passport", "Passport"], ["visa", "Visa"], ["insurance", "Travel insurance"], ["vaccination", "Vaccination"], ["id_card", "National ID"], ["permit", "Entry permit"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </SearchBar>
      <ErrorBox error={list.error} onRetry={list.reload} />
      {list.loading ? <Loading /> : list.data.results.length === 0 ? (
        <Empty title="No documents match">{status === "submitted" ? "Nothing is waiting for review." : "Change the filters to see more."}</Empty>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Booking</th><th>Traveler</th><th>Document</th><th>Number / expiry</th><th>Status</th><th>Updated</th><th /></tr></thead>
            <tbody>{list.data.results.map((d) => (
              <tr key={d.id}>
                <td><Link className="ref" to={`/bookings/${d.booking}`}>{d.booking_reference}</Link></td>
                <td>{d.traveler_name}</td>
                <td>{d.doc_type_label}</td>
                <td>{d.document_number || "—"}{d.expiry_date && <div className="small muted">exp. {date(d.expiry_date)}</div>}</td>
                <td><Badge value={d.status} />{d.reviewer_notes && <div className="small muted">“{d.reviewer_notes}”</div>}</td>
                <td>{dateTime(d.updated_at)}</td>
                <td className="row-actions">
                  <Link className="btn btn-ghost" to={`/bookings/${d.booking}`}>{staff && d.status === "submitted" ? "Review" : d.status === "verified" ? "View" : "Update"}</Link>
                </td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <Pagination page={list.page} count={list.data.count} onPage={list.setPage} />
    </>
  );
}

export function BookingTable({ rows, staff }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th>Reference</th><th>Trip</th><th>Departs</th><th>Seats</th>{staff && <th>Booked by</th>}
            <th>Total</th><th>Status</th><th>Documents</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((b) => (
            <tr key={b.id}>
              <td><Link to={`/bookings/${b.id}`} className="ref">{b.reference}</Link>{b.is_group && <div className="small muted">Group · {b.group_name}</div>}</td>
              <td>{b.package_title}<div className="small muted">{b.destination_name}</div></td>
              <td>{date(b.start_date)}</td>
              <td>{b.seats}</td>
              {staff && <td>{b.owner_username}{b.agent_username && <div className="small muted">Agent {b.agent_username}</div>}</td>}
              <td>{money(b.total_amount)}</td>
              <td><Badge value={b.status} /> {b.status !== "cancelled" && b.payment_status !== "paid" && <Badge value={b.payment_status} />}</td>
              <td><DocsPill s={b.documents_summary} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DocsPill({ s }) {
  if (!s?.total) return <span className="muted">—</span>;
  return <span className={`docs-pill ${s.complete ? "ok" : s.missing ? "bad" : "info"}`}>{s.verified}/{s.total} verified</span>;
}

export function BookingDetail({ id }) {
  const { user } = useAuth();
  const toast = useToast();
  const staff = can(user, "agent", "admin");
  const b = useLoad(() => api.get(`/bookings/${id}/`), [id]);
  const docs = useLoad(() => api.list("/documents/", { booking: id }), [id]);
  const pays = useLoad(() => api.list("/payments/", { booking: id }), [id]);
  const [tab, setTab] = useState("documents");
  const [cancel, setCancel] = useState(null);
  const [edit, setEdit] = useState(false);

  if (b.loading) return <Loading />;
  if (b.error) return <ErrorBox error={b.error} />;
  const bk = b.data;
  const reload = () => { b.reload(); docs.reload(); pays.reload(); };

  async function openCancel() {
    try {
      setCancel(await api.get(`/bookings/${bk.id}/cancellation-quote/`));
    } catch (e) {
      toast(e.message, "error");
    }
  }

  return (
    <>
      <PageHeader back="/bookings" title={`Booking ${bk.reference}`}
        subtitle={`${bk.package_title} · ${date(bk.start_date)} – ${date(bk.end_date)}`}
        actions={<>
          {bk.status === "reserved" && <Link className="btn btn-primary" to={`/book?booking=${bk.id}`}>Pay {money(bk.balance_due)}</Link>}
          {bk.itinerary_id && <Link className="btn btn-ghost" to={`/itineraries/${bk.itinerary_id}`}>Itinerary</Link>}
          {["reserved", "confirmed"].includes(bk.status) && <Button variant="ghost" onClick={() => setEdit(true)} icon="edit">Edit</Button>}
          {["reserved", "confirmed"].includes(bk.status) && <Button variant="danger-ghost" onClick={openCancel}>Cancel booking</Button>}
        </>}
      />

      <div className="status-strip">
        <div><span>Status</span><Badge value={bk.status} label={bk.status_label} /></div>
        <div><span>Payment</span><Badge value={bk.payment_status} /></div>
        <div><span>Total</span><strong>{money(bk.total_amount)}</strong></div>
        <div><span>Paid</span><strong>{money(bk.amount_paid)}</strong></div>
        {bk.status === "reserved" && <div><span>Pay by</span><strong>{dateTime(bk.payment_due_at)}</strong></div>}
        {bk.itinerary_code && <div><span>Itinerary code</span><strong className="code">{bk.itinerary_code}</strong></div>}
        {bk.status === "cancelled" && <>
          <div><span>Cancellation fee</span><strong>{money(bk.cancellation_fee)}</strong></div>
          <div><span>Refunded</span><strong>{money(bk.refund_amount)}</strong></div>
        </>}
      </div>
      {bk.status === "cancelled" && <p className="alert alert-muted"><Icon name="x" /> Cancelled {dateTime(bk.cancelled_at)} — {bk.cancellation_reason}</p>}

      <div className="detail-grid">
        <section className="panel">
          <Tabs value={tab} onChange={setTab} tabs={[
            { id: "documents", label: "Travel documents", count: bk.documents_summary.total },
            { id: "travelers", label: "Travelers", count: bk.travelers.length },
            { id: "payments", label: "Payments", count: pays.data?.length },
          ]} />
          {tab === "documents" && <DocumentChecklist docs={docs} staff={staff} locked={bk.status === "cancelled"} onChange={reload} />}
          {tab === "travelers" && (
            <ul className="people">
              {bk.travelers.map((t) => (
                <li key={t.id}><strong>{t.traveler_name}</strong><span className="muted">{t.traveler_email}</span>{t.is_lead && <Badge value="info" label="Lead" />}</li>
              ))}
            </ul>
          )}
          {tab === "payments" && (pays.data?.length ? (
            <table className="table compact">
              <thead><tr><th>Reference</th><th>Type</th><th>Method</th><th>Amount</th><th>Status</th><th>When</th></tr></thead>
              <tbody>{pays.data.map((p) => (
                <tr key={p.id}><td className="ref">{p.reference}</td><td>{p.kind}</td><td>{p.method_label}</td><td>{p.kind === "refund" ? "−" : ""}{money(p.amount)}</td><td><Badge value={p.status} />{p.failure_reason && <div className="small muted">{p.failure_reason}</div>}</td><td>{dateTime(p.created_at)}</td></tr>
              ))}</tbody>
            </table>
          ) : <Empty title="No payments yet">Payments and refunds appear here.</Empty>)}
        </section>
        <aside className="panel">
          <h2>Details</h2>
          <dl className="dl">
            <dt>Quote</dt><dd>{bk.quote_reference}</dd>
            <dt>Seats</dt><dd>{bk.seats}{bk.is_group ? ` · group "${bk.group_name}"` : ""}</dd>
            <dt>Contact</dt><dd>{bk.contact_name}<br /><span className="muted">{bk.contact_email} {bk.contact_phone}</span></dd>
            <dt>Booked by</dt><dd>{bk.owner_username} on {dateTime(bk.created_at)}</dd>
            {bk.agent_username && <><dt>Agent</dt><dd>{bk.agent_username}</dd></>}
            {bk.special_requests && <><dt>Requests</dt><dd>{bk.special_requests}</dd></>}
          </dl>
        </aside>
      </div>

      {cancel && <CancelDialog booking={bk} preview={cancel} onClose={() => setCancel(null)} onDone={() => { setCancel(null); reload(); }} />}
      {edit && <EditBooking booking={bk} staff={staff} onClose={() => setEdit(false)} onSaved={(nb) => { setEdit(false); b.setData(nb); }} />}
    </>
  );
}

function CancelDialog({ booking, preview, onClose, onDone }) {
  const toast = useToast();
  const f = useForm({ reason: "" });
  return (
    <Confirm title={`Cancel ${booking.reference}?`} confirmLabel="Cancel booking" busy={f.busy} onClose={onClose}
      onConfirm={() => f.submit(async (v) => {
        const r = await api.post(`/bookings/${booking.id}/cancel/`, v);
        toast(`Booking cancelled. Fee ${money(r.cancellation_fee)}, refund ${money(r.refund_amount)}.`);
        onDone();
      }, toast)}>
      <p>Under the <strong>{preview.policy}</strong> policy, cancelling {preview.days_before_departure} days before departure costs <strong>{Number(preview.fee_percent)}%</strong>.</p>
      <div className="trip-summary">
        <div><span>Paid so far</span><strong>{money(preview.amount_paid)}</strong></div>
        <div><span>Cancellation fee</span><strong className="bad-text">{money(preview.cancellation_fee)}</strong></div>
        <div><span>Refund</span><strong className="ok-text">{money(preview.refund_amount)}</strong></div>
      </div>
      <p className="small muted">Seats go back on sale and the itinerary is cancelled. This can't be undone.</p>
      <Field label="Reason" error={f.errors.reason}><textarea rows={2} required {...f.bind("reason")} /></Field>
    </Confirm>
  );
}

function EditBooking({ booking, staff, onClose, onSaved }) {
  const toast = useToast();
  const agents = useLoad(() => (staff ? api.list("/users/", { role: "agent" }).catch(() => []) : Promise.resolve([])), [staff]);
  const f = useForm({
    contact_name: booking.contact_name, contact_email: booking.contact_email, contact_phone: booking.contact_phone,
    special_requests: booking.special_requests, group_name: booking.group_name, agent: booking.agent || "",
  });
  return (
    <Modal title={`Edit ${booking.reference}`} onClose={onClose}
      footer={<><Button variant="ghost" onClick={onClose}>Discard</Button>
        <Button busy={f.busy} onClick={() => f.submit(async (v) => {
          const body = { ...v, agent: v.agent || null };
          if (!staff) delete body.agent;
          const r = await api.patch(`/bookings/${booking.id}/`, body);
          toast("Booking updated.");
          onSaved(r);
        }, toast)}>Save changes</Button></>}>
      <div className="grid-2">
        <Field label="Contact name" error={f.errors.contact_name}><input {...f.bind("contact_name")} /></Field>
        <Field label="Contact email" error={f.errors.contact_email}><input type="email" {...f.bind("contact_email")} /></Field>
        <Field label="Phone" error={f.errors.contact_phone}><input {...f.bind("contact_phone")} /></Field>
        {booking.is_group && <Field label="Group name" error={f.errors.group_name}><input {...f.bind("group_name")} /></Field>}
        {staff && agents.data?.length > 0 && (
          <Field label="Assigned agent" error={f.errors.agent}>
            <select {...f.bind("agent")}><option value="">Unassigned</option>{agents.data.map((a) => <option key={a.id} value={a.id}>{a.username}</option>)}</select>
          </Field>
        )}
      </div>
      <Field label="Special requests" error={f.errors.special_requests}><textarea rows={2} {...f.bind("special_requests")} /></Field>
    </Modal>
  );
}

export function DocumentChecklist({ docs, staff, locked, onChange }) {
  const toast = useToast();
  const [submit, setSubmit] = useState(null);
  const [review, setReview] = useState(null);
  if (docs.loading) return <Loading />;
  if (!docs.data?.length) return <Empty title="No documents required">This destination has no document checklist.</Empty>;
  const byTraveler = docs.data.reduce((a, d) => ((a[d.traveler_name] ||= []).push(d), a), {});
  return (
    <>
      {Object.entries(byTraveler).map(([name, list]) => (
        <div key={name} className="checklist">
          <h3>{name}</h3>
          <ul>
            {list.map((d) => (
              <li key={d.id} className={`check-${d.status}`}>
                <span className="check-mark" aria-hidden="true">{d.status === "verified" ? <Icon name="check" size={14} /> : null}</span>
                <div className="check-body">
                  <strong>{d.doc_type_label}</strong>
                  <span className="muted small">
                    {d.document_number && `No. ${d.document_number}`}{d.expiry_date && ` · expires ${date(d.expiry_date)}`}
                    {d.has_file && " · file attached"}{d.reviewer_notes && ` · “${d.reviewer_notes}”`}
                  </span>
                </div>
                <Badge value={d.status} />
                {!locked && d.status !== "verified" && <Button variant="ghost" onClick={() => setSubmit(d)}>{d.status === "missing" ? "Add" : "Update"}</Button>}
                {!locked && staff && d.status === "submitted" && <Button variant="ghost" onClick={() => setReview(d)}>Review</Button>}
              </li>
            ))}
          </ul>
        </div>
      ))}
      {submit && <SubmitDoc doc={submit} onClose={() => setSubmit(null)} onSaved={() => { setSubmit(null); toast("Document submitted for review."); onChange(); }} />}
      {review && <ReviewDoc doc={review} onClose={() => setReview(null)} onSaved={(r) => { setReview(null); toast(`Document ${r.status}.`); onChange(); }} />}
    </>
  );
}

function SubmitDoc({ doc, onClose, onSaved }) {
  const toast = useToast();
  const f = useForm({ document_number: doc.document_number || "", expiry_date: doc.expiry_date || "" });
  const [file, setFile] = useState(null);
  return (
    <Modal title={`${doc.doc_type_label} — ${doc.traveler_name}`} onClose={onClose}
      footer={<><Button variant="ghost" onClick={onClose}>Discard</Button>
        <Button busy={f.busy} onClick={() => f.submit(async (v) => {
          const fd = new FormData();
          fd.append("document_number", v.document_number);
          if (v.expiry_date) fd.append("expiry_date", v.expiry_date);
          if (file) fd.append("file", file);
          await api.patch(`/documents/${doc.id}/`, fd);
          onSaved();
        }, toast)}>Submit for review</Button></>}>
      <div className="grid-2">
        <Field label="Document number" error={f.errors.document_number}><input {...f.bind("document_number")} /></Field>
        <Field label="Expiry date" error={f.errors.expiry_date}><input type="date" {...f.bind("expiry_date")} /></Field>
      </div>
      <Field label="Scan (optional)" error={f.errors.file} hint="PDF, PNG or JPEG up to 5 MB. Use sample files only — no real documents.">
        <input type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={(e) => setFile(e.target.files[0])} />
      </Field>
    </Modal>
  );
}

function ReviewDoc({ doc, onClose, onSaved }) {
  const toast = useToast();
  const f = useForm({ notes: "" });
  const go = (decision) => f.submit(async (v) => onSaved(await api.post(`/documents/${doc.id}/review/`, { decision, notes: v.notes })), toast);
  return (
    <Modal title={`Review ${doc.doc_type_label}`} onClose={onClose}
      footer={<><Button variant="danger-ghost" busy={f.busy} onClick={() => go("rejected")}>Reject</Button><Button busy={f.busy} onClick={() => go("verified")}>Verify</Button></>}>
      <dl className="dl">
        <dt>Traveler</dt><dd>{doc.traveler_name}</dd>
        <dt>Number</dt><dd>{doc.document_number || "—"}</dd>
        <dt>Expiry</dt><dd>{date(doc.expiry_date)}</dd>
        <dt>File</dt><dd>{doc.has_file ? "Attached" : "None"}</dd>
      </dl>
      <Field label="Notes" error={f.errors.notes} hint="Required when rejecting."><textarea rows={2} {...f.bind("notes")} /></Field>
    </Modal>
  );
}
