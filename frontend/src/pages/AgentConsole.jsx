import { useState } from "react";
import { api, date, dateTime, money } from "../api.js";
import { Badge, Button, Confirm, Empty, ErrorBox, Link, Loading, Modal, PageHeader, SeatMeter, Stat, Tabs, can, go, useAuth, useLoad, useRoute, useToast } from "../ui.jsx";
import Crud from "./Crud.jsx";
import { BookingTable } from "./Bookings.jsx";

const DOC_TYPES = [["passport", "Passport"], ["visa", "Visa"], ["insurance", "Travel insurance"], ["vaccination", "Vaccination"], ["id_card", "National ID"], ["permit", "Entry permit"]];
const SERVICE_TYPES = [["hotel", "Hotel"], ["transport", "Transport"], ["guide", "Tour guide"], ["activity", "Activity"], ["airline", "Airline"]];

export default function AgentConsole() {
  const { query } = useRoute();
  const tab = query.tab || "queue";
  const setTab = (t) => go(`/agent?tab=${t}`);
  return (
    <>
      <PageHeader title="Agent console" subtitle="Work queues, catalog, availability and supplier coordination." />
      <Tabs value={tab} onChange={setTab} tabs={[
        { id: "queue", label: "Work queue" },
        { id: "catalog", label: "Destinations & packages" },
        { id: "availability", label: "Availability" },
        { id: "suppliers", label: "Supplier assignments" },
      ]} />
      {tab === "queue" && <Queue />}
      {tab === "catalog" && <Catalog />}
      {tab === "availability" && <Availability />}
      {tab === "suppliers" && <Assignments />}
    </>
  );
}

function Queue() {
  const data = useLoad(() => Promise.all([
    api.get("/reports/summary/"),
    api.get("/bookings/", { status: "reserved", ordering: "payment_due_at", page_size: 8 }),
    api.get("/documents/", { status: "submitted", page_size: 8 }),
    api.get("/supplier-assignments/", { status: "requested", page_size: 8 }),
  ]), []);
  if (data.loading) return <Loading />;
  if (data.error) return <ErrorBox error={data.error} onRetry={data.reload} />;
  const [r, reserved, docs, reqs] = data.data;
  return (
    <>
      <div className="stats">
        <Stat label="Awaiting payment" value={r.totals.reserved} note={money(r.totals.outstanding_balance)} tone="warn" />
        <Stat label="Documents to review" value={r.totals.documents_pending_review} tone="info" />
        <Stat label="Supplier requests open" value={r.catalog.supplier_requests_pending} />
        <Stat label="Live seat holds" value={r.catalog.active_holds} note={`${r.catalog.quotes_issued} open quotes`} />
      </div>
      <div className="grid-2 gap-lg">
        <section className="panel">
          <h2>Reservations awaiting payment</h2>
          {reserved.results.length === 0 ? <p className="muted">Nothing waiting. All reservations are paid.</p> : (
            <ul className="queue">
              {reserved.results.map((b) => (
                <li key={b.id}><Link to={`/bookings/${b.id}`} className="ref">{b.reference}</Link><span>{b.package_title} · {b.seats} seats</span><span className="small warn-text">due {dateTime(b.payment_due_at)}</span></li>
              ))}
            </ul>
          )}
        </section>
        <section className="panel">
          <h2>Documents to review</h2>
          {docs.results.length === 0 ? <p className="muted">No documents waiting for review.</p> : (
            <ul className="queue">
              {docs.results.map((d) => (
                <li key={d.id}><Link to={`/bookings/${d.booking}`} className="ref">{d.booking_reference}</Link><span>{d.doc_type_label} · {d.traveler_name}</span><Badge value={d.status} /></li>
              ))}
            </ul>
          )}
        </section>
        <section className="panel">
          <h2>Supplier requests without a reply</h2>
          {reqs.results.length === 0 ? <p className="muted">Every supplier has responded.</p> : (
            <ul className="queue">
              {reqs.results.map((a) => (
                <li key={a.id}><strong>{a.supplier_name}</strong><span>{a.service_description}</span><span className="small muted">{a.package_title} · {date(a.start_date)}</span></li>
              ))}
            </ul>
          )}
        </section>
        <section className="panel">
          <h2>Latest bookings</h2>
          <LatestBookings />
        </section>
      </div>
    </>
  );
}

function LatestBookings() {
  const d = useLoad(() => api.get("/bookings/", { ordering: "-created_at", page_size: 5 }), []);
  if (d.loading) return <Loading />;
  return d.data?.results?.length ? <BookingTable rows={d.data.results} staff /> : <p className="muted">No bookings yet.</p>;
}

function Catalog() {
  const [sub, setSub] = useState("packages");
  const dests = useLoad(() => api.list("/destinations/", { ordering: "name" }), [sub]);
  const policies = useLoad(() => api.list("/cancellation-policies/"), []);
  return (
    <>
      <div className="seg" role="tablist">
        {[["packages", "Tour packages"], ["destinations", "Destinations"]].map(([v, l]) => (
          <button key={v} role="tab" aria-selected={sub === v} className={sub === v ? "on" : ""} onClick={() => setSub(v)}>{l}</button>
        ))}
      </div>
      {sub === "destinations" ? (
        <Crud path="/destinations/" noun="destination" ordering="name" canDelete
          searchPlaceholder="Search destinations, countries, regions"
          filters={[{ name: "status", label: "Status", options: [["active", "Active"], ["inactive", "Inactive"]] }]}
          defaults={{ status: "active", required_documents: ["passport"] }}
          columns={[
            { label: "Destination", render: (d) => <><strong>{d.name}</strong><div className="small muted">{d.region}</div></> },
            { label: "Country", key: "country" },
            { label: "Packages", render: (d) => `${d.published_package_count} published / ${d.package_count}` },
            { label: "Documents required", render: (d) => d.required_documents.join(", ") || "—" },
            { label: "Status", render: (d) => <Badge value={d.status} /> },
          ]}
          fields={[
            { name: "name", label: "Name", required: true },
            { name: "country", label: "Country", required: true },
            { name: "region", label: "Region" },
            { name: "status", label: "Status", type: "select", options: [["active", "Active"], ["inactive", "Inactive — unpublishes its packages"]] },
            { name: "description", label: "Description", type: "textarea" },
            { name: "required_documents", label: "Travel document checklist for bookings", type: "multi", options: DOC_TYPES },
          ]} />
      ) : (
        <Crud path="/packages/" noun="package" ordering="title" canDelete
          searchPlaceholder="Search title, code, destination"
          filters={[
            { name: "status", label: "Status", options: [["published", "Published"], ["draft", "Draft"], ["archived", "Archived"]] },
            { name: "destination", label: "Destination", options: (dests.data || []).map((d) => [d.id, d.name]) },
          ]}
          defaults={{ status: "draft", duration_days: 5 }}
          columns={[
            { label: "Package", render: (p) => <><Link to={`/packages/${p.id}`}><strong>{p.title}</strong></Link><div className="small muted">{p.code} · {p.category}</div></> },
            { label: "Destination", key: "destination_name" },
            { label: "Days", key: "duration_days" },
            { label: "Price", render: (p) => money(p.base_price) },
            { label: "Open departures", render: (p) => `${p.upcoming_departures} · ${p.total_available} seats` },
            { label: "Policy", key: "cancellation_policy_name" },
            { label: "Status", render: (p) => <Badge value={p.status} /> },
          ]}
          fields={[
            { name: "code", label: "Code", required: true, hint: "Unique, e.g. MAR-SAF5" },
            { name: "title", label: "Title", required: true },
            { name: "destination", label: "Destination", type: "select", required: true, options: () => (dests.data || []).map((d) => [d.id, `${d.name}, ${d.country}`]) },
            { name: "category", label: "Trip type", type: "select", options: ["Safari", "Beach", "Culture", "Adventure", "City", "Road trip"].map((c) => [c, c]) },
            { name: "duration_days", label: "Duration (days)", type: "number", min: 1, required: true },
            { name: "base_price", label: "Price per person (USD)", type: "number", step: "0.01", min: 1, required: true },
            { name: "cancellation_policy", label: "Cancellation policy", type: "select", required: true, options: () => (policies.data || []).map((p) => [p.id, p.name]) },
            { name: "status", label: "Status", type: "select", options: [["draft", "Draft"], ["published", "Published"], ["archived", "Archived"]] },
            { name: "summary", label: "Summary", type: "textarea" },
            { name: "inclusions", label: "Inclusions (comma separated)", type: "textarea" },
          ]} />
      )}
    </>
  );
}

function Availability() {
  const toast = useToast();
  const pkgs = useLoad(() => api.list("/packages/", { ordering: "title" }), []);
  const [manifest, setManifest] = useState(null);
  const [cancelling, setCancelling] = useState(null);
  return (
    <>
      <Crud path="/departures/" noun="departure" ordering="start_date" canDelete
        searchPlaceholder="Search package or destination"
        extraParams={{ start_date__gte: new Date().toISOString().slice(0, 10) }}
        filters={[
          { name: "status", label: "Status", options: [["open", "Open"], ["closed", "Closed"], ["cancelled", "Cancelled"]] },
          { name: "package", label: "Package", options: (pkgs.data || []).map((p) => [p.id, p.code]) },
        ]}
        defaults={{ status: "open", capacity: 16 }}
        columns={[
          { label: "Departure", render: (d) => <><strong>{date(d.start_date)}</strong><div className="small muted">{d.package_code} · {d.destination_name}</div></> },
          { label: "Seats", render: (d) => <div className="seat-cell"><SeatMeter compact capacity={d.capacity} booked={d.seats_booked} held={d.held_seats} /><span className="small">{d.seats_booked} booked · {d.held_seats} held · {d.available_seats} free of {d.capacity}</span></div> },
          { label: "Price", render: (d) => money(d.unit_price) },
          { label: "Suppliers", key: "supplier_count" },
          { label: "Status", render: (d) => <Badge value={d.status === "open" ? d.availability_label : d.status} /> },
        ]}
        rowActions={(d, reload) => <>
          <Button variant="ghost" onClick={() => setManifest(d)}>Manifest</Button>
          {d.status !== "cancelled" && <Button variant="danger-ghost" onClick={() => setCancelling({ d, reload })}>Cancel</Button>}
        </>}
        fields={[
          { name: "package", label: "Package", type: "select", required: true, readOnlyOnEdit: true, options: () => (pkgs.data || []).map((p) => [p.id, `${p.code} · ${p.title}`]) },
          { name: "start_date", label: "Start date", type: "date", required: true },
          { name: "capacity", label: "Capacity (seats)", type: "number", min: 1, required: true, hint: "Can't go below seats already booked or held" },
          { name: "price_override", label: "Price override (optional)", type: "number", step: "0.01" },
          { name: "status", label: "Sales", type: "select", options: [["open", "Open for booking"], ["closed", "Closed for sale"]] },
          { name: "notes", label: "Internal notes" },
        ]} />
      {manifest && <Manifest dep={manifest} onClose={() => setManifest(null)} />}
      {cancelling && (
        <Confirm title={`Cancel departure on ${date(cancelling.d.start_date)}?`} confirmLabel="Cancel departure" onClose={() => setCancelling(null)}
          onConfirm={async () => {
            try {
              await api.post(`/departures/${cancelling.d.id}/cancel/`);
              toast("Departure cancelled. Bookings were cancelled with a full refund.");
              cancelling.reload();
            } catch (e) {
              toast(e.message, "error");
            }
            setCancelling(null);
          }}>
          <p>All {cancelling.d.seats_booked} booked seats will be cancelled with a <strong>full refund</strong>, holds released and supplier requests cancelled. This can't be undone.</p>
        </Confirm>
      )}
    </>
  );
}

function Manifest({ dep, onClose }) {
  const m = useLoad(() => api.get(`/departures/${dep.id}/manifest/`), [dep.id]);
  return (
    <Modal title={`Manifest · ${dep.package_code} · ${date(dep.start_date)}`} onClose={onClose} wide>
      {m.loading ? <Loading /> : m.data.length === 0 ? <Empty title="No travelers booked yet" /> : (
        <table className="table compact">
          <thead><tr><th>Booking</th><th>Travelers</th><th>Status</th><th>Docs</th></tr></thead>
          <tbody>{m.data.map((b) => (
            <tr key={b.id}><td><Link to={`/bookings/${b.id}`} className="ref" onClick={onClose}>{b.reference}</Link>{b.is_group && <div className="small muted">{b.group_name}</div>}</td>
              <td>{b.travelers.map((t) => t.traveler_name).join(", ")}</td><td><Badge value={b.status} /></td>
              <td>{b.documents_summary.verified}/{b.documents_summary.total}</td></tr>
          ))}</tbody>
        </table>
      )}
    </Modal>
  );
}

function Assignments() {
  const { user } = useAuth();
  const toast = useToast();
  const sups = useLoad(() => api.list("/suppliers/", { status: "active" }), []);
  const deps = useLoad(() => api.list("/departures/", { status: "open", start_date__gte: new Date().toISOString().slice(0, 10), ordering: "start_date" }), []);
  const [sub, setSub] = useState("assignments");
  return (
    <>
      <div className="seg" role="tablist">
        {[["assignments", "Assignments"], ["directory", "Supplier directory"]].map(([v, l]) => (
          <button key={v} role="tab" aria-selected={sub === v} className={sub === v ? "on" : ""} onClick={() => setSub(v)}>{l}</button>
        ))}
      </div>
      {sub === "assignments" ? (
        <Crud path="/supplier-assignments/" noun="assignment" ordering="departure__start_date"
          searchPlaceholder="Search supplier, service or package"
          filters={[
            { name: "status", label: "Status", options: [["requested", "Requested"], ["confirmed", "Confirmed"], ["declined", "Declined"], ["cancelled", "Cancelled"]] },
            { name: "supplier", label: "Supplier", options: (sups.data || []).map((s) => [s.id, s.name]) },
          ]}
          columns={[
            { label: "Supplier", render: (a) => <><strong>{a.supplier_name}</strong><div className="small muted">{a.supplier_type}</div></> },
            { label: "Service", render: (a) => <>{a.service_description}{a.supplier_notes && <div className="small muted">“{a.supplier_notes}”</div>}</> },
            { label: "Departure", render: (a) => <>{a.package_title}<div className="small muted">{date(a.start_date)} · {a.seats_booked} booked</div></> },
            { label: "Cost", render: (a) => money(a.cost) },
            { label: "Status", render: (a) => <Badge value={a.status} /> },
          ]}
          rowActions={(a, reload) => !["cancelled", "declined"].includes(a.status) && (
            <Button variant="danger-ghost" onClick={async () => {
              if (!window.confirm(`Cancel the request to ${a.supplier_name}?`)) return;
              try { await api.post(`/supplier-assignments/${a.id}/cancel/`); toast("Assignment cancelled."); reload(); } catch (e) { toast(e.message, "error"); }
            }}>Cancel</Button>
          )}
          fields={[
            { name: "departure", label: "Departure", type: "select", required: true, readOnlyOnEdit: true, options: () => (deps.data || []).map((d) => [d.id, `${d.package_code} · ${date(d.start_date)}`]) },
            { name: "supplier", label: "Supplier", type: "select", required: true, readOnlyOnEdit: true, options: () => (sups.data || []).map((s) => [s.id, `${s.name} (${s.service_type_label})`]) },
            { name: "service_description", label: "Service", required: true, span: true },
            { name: "service_date", label: "Service date", type: "date" },
            { name: "cost", label: "Cost (USD)", type: "number", step: "0.01", min: 0 },
          ]} />
      ) : (
        <Crud path="/suppliers/" noun="supplier" ordering="name" canCreate={can(user, "admin")} canEdit={can(user, "admin")}
          filters={[{ name: "service_type", label: "Type", options: SERVICE_TYPES }, { name: "status", label: "Status", options: [["active", "Active"], ["suspended", "Suspended"]] }]}
          defaults={{ status: "active" }}
          columns={[
            { label: "Supplier", render: (s) => <><strong>{s.name}</strong><div className="small muted">{s.contact_email}</div></> },
            { label: "Type", key: "service_type_label" },
            { label: "Country", key: "country" },
            { label: "Portal login", render: (s) => s.username || "—" },
            { label: "Open requests", key: "active_assignments" },
            { label: "Status", render: (s) => <Badge value={s.status} /> },
          ]}
          fields={[
            { name: "name", label: "Name", required: true },
            { name: "service_type", label: "Service type", type: "select", required: true, options: SERVICE_TYPES },
            { name: "contact_email", label: "Contact email", type: "email", required: true },
            { name: "phone", label: "Phone" },
            { name: "country", label: "Country" },
            { name: "status", label: "Status", type: "select", options: [["active", "Active"], ["suspended", "Suspended"]] },
          ]} />
      )}
    </>
  );
}
