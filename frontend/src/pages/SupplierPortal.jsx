import { useState } from "react";
import { api, date, money } from "../api.js";
import { Badge, Button, Empty, ErrorBox, Field, Loading, Modal, PageHeader, Pagination, SearchBar, Stat, useForm, useLoad, usePaged, useToast } from "../ui.jsx";

export default function SupplierPortal() {
  const toast = useToast();
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const list = usePaged("/supplier-assignments/", { status, search, ordering: "departure__start_date" });
  const report = useLoad(() => api.get("/reports/summary/"), [list.data]);
  const [responding, setResponding] = useState(null);

  return (
    <>
      <PageHeader title="Supplier portal" subtitle="Service requests from OmniTourism agents. Confirm or decline each one." />
      {report.data?.scope === "supplier" && (
        <div className="stats">
          <Stat label="Waiting for your reply" value={report.data.assignments_by_status.requested || 0} tone="warn" />
          <Stat label="Confirmed" value={report.data.assignments_by_status.confirmed || 0} note={money(report.data.confirmed_value)} />
          <Stat label="Upcoming services" value={report.data.upcoming_services} />
        </div>
      )}
      <SearchBar value={search} onChange={setSearch} placeholder="Search service or package">
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
          <option value="">All statuses</option>
          <option value="requested">Requested</option>
          <option value="confirmed">Confirmed</option>
          <option value="declined">Declined</option>
          <option value="cancelled">Cancelled</option>
        </select>
      </SearchBar>
      <ErrorBox error={list.error} onRetry={list.reload} />
      {list.loading ? <Loading /> : list.data.results.length === 0 ? (
        <Empty title="No service requests">New requests from agents will appear here.</Empty>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Service</th><th>Trip</th><th>Service date</th><th>Group size</th><th>Value</th><th>Status</th><th /></tr></thead>
            <tbody>{list.data.results.map((a) => (
              <tr key={a.id}>
                <td><strong>{a.service_description}</strong>{a.supplier_notes && <div className="small muted">Your note: {a.supplier_notes}</div>}</td>
                <td>{a.package_title}<div className="small muted">Departs {date(a.start_date)}</div></td>
                <td>{date(a.service_date)}</td>
                <td>{a.seats_booked} travelers</td>
                <td>{money(a.cost)}</td>
                <td><Badge value={a.status} /></td>
                <td className="row-actions">{["requested", "confirmed"].includes(a.status) && <Button variant="ghost" onClick={() => setResponding(a)}>{a.status === "requested" ? "Respond" : "Change"}</Button>}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <Pagination page={list.page} count={list.data.count} onPage={list.setPage} />
      {responding && <Respond a={responding} onClose={() => setResponding(null)} onDone={(r) => { setResponding(null); toast(`Request ${r.status}.`); list.reload(); }} />}
    </>
  );
}

function Respond({ a, onClose, onDone }) {
  const toast = useToast();
  const f = useForm({ notes: a.supplier_notes || "" });
  const send = (decision) => f.submit(async (v) => onDone(await api.post(`/supplier-assignments/${a.id}/respond/`, { decision, notes: v.notes })), toast);
  return (
    <Modal title={a.service_description} onClose={onClose}
      footer={<><Button variant="danger-ghost" busy={f.busy} onClick={() => send("declined")}>Decline</Button><Button busy={f.busy} onClick={() => send("confirmed")}>Confirm service</Button></>}>
      <p>{a.package_title}, departing {date(a.start_date)} with {a.seats_booked} travelers booked so far.</p>
      <Field label="Note to the agent" error={f.errors.notes}><textarea rows={3} {...f.bind("notes")} /></Field>
    </Modal>
  );
}
