import { useState } from "react";
import { api, date } from "../api.js";
import { Badge, Button, Confirm, Empty, ErrorBox, Field, Icon, Loading, Modal, PageHeader, Pagination, SearchBar, can, useAuth, useForm, usePaged, useToast } from "../ui.jsx";

const BLANK = { first_name: "", last_name: "", email: "", phone: "", date_of_birth: "", nationality: "", passport_number: "", passport_expiry: "", dietary_needs: "" };

export function TravelerForm({ traveler, owner, onClose, onSaved }) {
  const toast = useToast();
  const f = useForm(traveler ? { ...BLANK, ...Object.fromEntries(Object.entries(traveler).map(([k, v]) => [k, v ?? ""])) } : BLANK);
  const save = () => f.submit(async (v) => {
    const body = Object.fromEntries(Object.keys(BLANK).map((k) => [k, v[k] === "" && /date|expiry/.test(k) ? null : v[k]]));
    const t = traveler ? await api.patch(`/travelers/${traveler.id}/`, body) : await api.post("/travelers/", owner ? { ...body, owner } : body);
    toast(traveler ? "Traveler updated." : `${t.full_name} added.`);
    onSaved(t);
  }, toast);
  return (
    <Modal title={traveler ? `Edit ${traveler.full_name}` : "Add traveler profile"} onClose={onClose} wide
      footer={<><Button variant="ghost" onClick={onClose}>Discard</Button><Button busy={f.busy} onClick={save}>{traveler ? "Save changes" : "Add traveler"}</Button></>}>
      <form onSubmit={(e) => { e.preventDefault(); save(); }} className="grid-2">
        <Field label="First name" error={f.errors.first_name}><input required {...f.bind("first_name")} /></Field>
        <Field label="Last name" error={f.errors.last_name}><input required {...f.bind("last_name")} /></Field>
        <Field label="Email" error={f.errors.email}><input type="email" required {...f.bind("email")} /></Field>
        <Field label="Phone" error={f.errors.phone}><input {...f.bind("phone")} /></Field>
        <Field label="Date of birth" error={f.errors.date_of_birth}><input type="date" {...f.bind("date_of_birth")} /></Field>
        <Field label="Nationality" error={f.errors.nationality}><input {...f.bind("nationality")} /></Field>
        <Field label="Passport number" error={f.errors.passport_number} hint="Fictional values only"><input {...f.bind("passport_number")} /></Field>
        <Field label="Passport expiry" error={f.errors.passport_expiry}><input type="date" {...f.bind("passport_expiry")} /></Field>
        <Field label="Dietary needs" error={f.errors.dietary_needs} className="span-2"><input {...f.bind("dietary_needs")} /></Field>
        <button type="submit" hidden />
      </form>
    </Modal>
  );
}

export default function Travelers() {
  const { user } = useAuth();
  const toast = useToast();
  const staff = can(user, "agent", "admin");
  const [search, setSearch] = useState("");
  const list = usePaged("/travelers/", { search, ordering: "last_name" });
  const [editing, setEditing] = useState(null);
  const [removing, setRemoving] = useState(null);
  const [busy, setBusy] = useState(false);

  async function remove() {
    setBusy(true);
    try {
      await api.del(`/travelers/${removing.id}/`);
      toast(`${removing.full_name} removed.`);
      setRemoving(null);
      list.reload();
    } catch (e) {
      toast(e.message, "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title={staff ? "Traveler profiles" : "My travelers"}
        subtitle="Profiles are reused across bookings and pre-fill the travel document checklist."
        actions={<Button icon="plus" onClick={() => setEditing("new")}>Add traveler</Button>} />
      <SearchBar value={search} onChange={setSearch} placeholder="Search by name, email, passport or nationality" />
      <ErrorBox error={list.error} onRetry={list.reload} />
      {list.loading ? <Loading /> : list.data.results.length === 0 ? (
        <Empty title={search ? "No travelers match" : "No traveler profiles yet"} action={!search && <Button icon="plus" onClick={() => setEditing("new")}>Add traveler</Button>}>
          {search ? "Try another name or email." : "Add yourself and anyone you travel with."}
        </Empty>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Name</th><th>Email</th><th>Nationality</th><th>Passport</th><th>Bookings</th>{staff && <th>Account</th>}<th /></tr></thead>
            <tbody>
              {list.data.results.map((t) => (
                <tr key={t.id}>
                  <td><strong>{t.full_name}</strong>{t.date_of_birth && <div className="small muted">Born {date(t.date_of_birth)}</div>}</td>
                  <td>{t.email}</td>
                  <td>{t.nationality || "—"}</td>
                  <td><Badge value={t.passport_status} />{t.passport_expiry && <div className="small muted">exp. {date(t.passport_expiry)}</div>}</td>
                  <td>{t.booking_count}</td>
                  {staff && <td>{t.owner_username}</td>}
                  <td className="row-actions">
                    <button className="icon-btn" aria-label={`Edit ${t.full_name}`} onClick={() => setEditing(t)}><Icon name="edit" /></button>
                    <button className="icon-btn" aria-label={`Remove ${t.full_name}`} onClick={() => setRemoving(t)}><Icon name="x" /></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Pagination page={list.page} count={list.data.count} onPage={list.setPage} />
      {editing && <TravelerForm traveler={editing === "new" ? null : editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); list.reload(); }} />}
      {removing && (
        <Confirm title={`Remove ${removing.full_name}?`} confirmLabel="Remove traveler" busy={busy} onClose={() => setRemoving(null)} onConfirm={remove}>
          <p>The profile is deleted permanently. Travelers on active bookings can't be removed.</p>
        </Confirm>
      )}
    </>
  );
}
