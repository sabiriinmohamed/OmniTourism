import { useState } from "react";
import { dateTime } from "../api.js";
import { Badge, Empty, ErrorBox, Loading, PageHeader, Pagination, SearchBar, Tabs, usePaged } from "../ui.jsx";
import Crud from "./Crud.jsx";

const ROLES = [["traveler", "Traveler"], ["agent", "Travel agent"], ["supplier", "Supplier"], ["admin", "Admin"]];

export default function Admin() {
  const [tab, setTab] = useState("users");
  return (
    <>
      <PageHeader title="Administration" subtitle="Users and roles, published cancellation policies and the audit trail." />
      <Tabs value={tab} onChange={setTab} tabs={[
        { id: "users", label: "Users & roles" },
        { id: "policies", label: "Cancellation policies" },
        { id: "audit", label: "Audit log" },
      ]} />
      {tab === "users" && (
        <Crud path="/users/" noun="user" ordering="username" canDelete
          filters={[{ name: "role", label: "Role", options: ROLES }, { name: "is_active", label: "Active", options: [["true", "Active"], ["false", "Deactivated"]] }]}
          defaults={{ role: "traveler", is_active: "true" }}
          toBody={(b) => ({ ...b, is_active: b.is_active === true || b.is_active === "true", password: b.password || undefined })}
          fromRow={(r) => ({ ...r, is_active: String(r.is_active), password: "" })}
          columns={[
            { label: "User", render: (u) => <><strong>{u.username}</strong><div className="small muted">{u.first_name} {u.last_name}</div></> },
            { label: "Email", key: "email" },
            { label: "Role", render: (u) => u.role_label },
            { label: "Last sign-in", render: (u) => dateTime(u.last_login) },
            { label: "Status", render: (u) => <Badge value={u.is_active ? "active" : "inactive"} /> },
          ]}
          fields={[
            { name: "username", label: "Username", required: true },
            { name: "email", label: "Email", type: "email" },
            { name: "first_name", label: "First name" },
            { name: "last_name", label: "Last name" },
            { name: "role", label: "Role", type: "select", required: true, options: ROLES },
            { name: "is_active", label: "Account", type: "select", options: [["true", "Active"], ["false", "Deactivated"]] },
            { name: "password", label: "Password", type: "password", hint: "Required for new users. Leave blank to keep the current one." },
          ]} />
      )}
      {tab === "policies" && (
        <Crud path="/cancellation-policies/" noun="policy" canDelete
          columns={[
            { label: "Policy", render: (p) => <><strong>{p.name}</strong><div className="small muted">{p.description}</div></> },
            { label: "Fee schedule", render: (p) => p.tiers.map((t) => `${t.min_days}+ days: ${t.fee_percent}%`).join(" · ") },
          ]}
          fields={[
            { name: "name", label: "Name", required: true },
            { name: "description", label: "Description", type: "textarea" },
            { name: "tiers", label: "Fee tiers (JSON)", type: "json", placeholder: '[{"min_days": 30, "fee_percent": 0}, {"min_days": 0, "fee_percent": 100}]',
              hint: "Each tier: cancelled at least min_days before departure → fee_percent. Must include min_days 0." },
          ]} />
      )}
      {tab === "audit" && <Audit />}
    </>
  );
}

function Audit() {
  const [search, setSearch] = useState("");
  const [entity, setEntity] = useState("");
  const list = usePaged("/audit-logs/", { search, entity, ordering: "-created_at", page_size: 20 });
  return (
    <>
      <SearchBar value={search} onChange={setSearch} placeholder="Search action, user or summary">
        <select value={entity} onChange={(e) => setEntity(e.target.value)} aria-label="Record type">
          <option value="">All records</option>
          {["Booking", "Payment", "SeatHold", "Quote", "Itinerary", "Departure", "Package", "Destination", "TravelDocument", "SupplierAssignment", "User"].map((e) => <option key={e}>{e}</option>)}
        </select>
      </SearchBar>
      <ErrorBox error={list.error} onRetry={list.reload} />
      {list.loading ? <Loading /> : list.data.results.length === 0 ? <Empty title="No audit entries match" /> : (
        <div className="table-wrap">
          <table className="table compact">
            <thead><tr><th>When</th><th>User</th><th>Action</th><th>Record</th><th>Summary</th><th>IP</th></tr></thead>
            <tbody>{list.data.results.map((a) => (
              <tr key={a.id}><td>{dateTime(a.created_at)}</td><td>{a.actor_username || "system"}</td><td><code>{a.action}</code></td><td>{a.entity} #{a.entity_id}</td><td>{a.summary}</td><td className="small muted">{a.ip_address || "—"}</td></tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <Pagination page={list.page} count={list.data.count} pageSize={20} onPage={list.setPage} />
    </>
  );
}
