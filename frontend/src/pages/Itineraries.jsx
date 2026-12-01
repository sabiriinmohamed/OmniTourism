import { useState } from "react";
import { api, date, dateTime } from "../api.js";
import { Badge, Button, Confirm, Empty, ErrorBox, Field, Icon, Link, Loading, Modal, PageHeader, Pagination, PlacePhoto, SearchBar, Tabs, can, go, useAuth, useForm, useLoad, usePaged, useToast } from "../ui.jsx";

export default function Itineraries() {
  const { user } = useAuth();
  const staff = can(user, "agent", "admin");
  const [tab, setTab] = useState(staff ? "templates" : "trips");
  const [search, setSearch] = useState("");
  const list = usePaged("/itineraries/", { search, template: tab === "templates" ? "true" : "false", ordering: "-updated_at" });
  const [creating, setCreating] = useState(false);

  return (
    <>
      <PageHeader title="Itineraries"
        subtitle={staff ? "Build day-by-day plans for packages. Each confirmed booking gets its own copy with a confirmation code." : "Confirmed day-by-day plans for your trips."}
        actions={staff && <Button icon="plus" onClick={() => setCreating(true)}>New itinerary</Button>} />
      <Tabs value={tab} onChange={setTab} tabs={[
        { id: "trips", label: staff ? "Booking itineraries" : "My trips" },
        { id: "templates", label: "Package plans" },
      ]} />
      <SearchBar value={search} onChange={setSearch} placeholder="Search title, package, booking or confirmation code" />
      <ErrorBox error={list.error} onRetry={list.reload} />
      {list.loading ? <Loading /> : list.data.results.length === 0 ? (
        <Empty title={tab === "trips" ? "No confirmed itineraries yet" : "No package plans"}
          action={tab === "trips" && !staff && <Link className="btn btn-primary" to="/">Book a trip</Link>}>
          {tab === "trips" ? "An itinerary is confirmed automatically once a booking is paid." : "Create a plan so confirmed bookings get a full schedule."}
        </Empty>
      ) : (
        <div className="itin-grid">
          {list.data.results.map((it) => (
            <Link key={it.id} to={`/itineraries/${it.id}`} className="itin-card">
              <PlacePhoto src={it.image_url} alt={`${it.package_title}, ${it.destination_name}`} className="itin-photo" />
              <div className="itin-head">
                <Badge value={it.status} />
                {it.confirmation_code && <span className="code">{it.confirmation_code}</span>}
              </div>
              <h3>{it.title}</h3>
              <p className="muted">{it.destination_name}{it.start_date && ` · starts ${date(it.start_date)}`}</p>
              <p className="small">{it.item_count} scheduled item{it.item_count === 1 ? "" : "s"}{it.booking_reference && ` · booking ${it.booking_reference}`}</p>
            </Link>
          ))}
        </div>
      )}
      <Pagination page={list.page} count={list.data.count} onPage={list.setPage} />
      {creating && <NewItinerary onClose={() => setCreating(false)} />}
    </>
  );
}

function NewItinerary({ onClose }) {
  const toast = useToast();
  const pkgs = useLoad(() => api.list("/packages/", { ordering: "title" }), []);
  const f = useForm({ package: "", title: "", status: "draft" });
  return (
    <Modal title="New package itinerary" onClose={onClose}
      footer={<><Button variant="ghost" onClick={onClose}>Discard</Button>
        <Button busy={f.busy} onClick={() => f.submit(async (v) => {
          const it = await api.post("/itineraries/", v);
          toast("Itinerary created. Add the daily schedule.");
          go(`/itineraries/${it.id}`);
        }, toast)}>Create itinerary</Button></>}>
      <Field label="Package" error={f.errors.package}>
        <select required {...f.bind("package")}>
          <option value="">Choose a package</option>
          {pkgs.data?.map((p) => <option key={p.id} value={p.id}>{p.code} · {p.title}</option>)}
        </select>
      </Field>
      <Field label="Title" error={f.errors.title}><input required {...f.bind("title")} placeholder="e.g. Classic 5-day plan" /></Field>
    </Modal>
  );
}

export function ItineraryDetail({ id }) {
  const { user } = useAuth();
  const toast = useToast();
  const staff = can(user, "agent", "admin");
  const it = useLoad(() => api.get(`/itineraries/${id}/`), [id]);
  const suppliers = useLoad(() => (staff ? api.list("/suppliers/", { status: "active" }) : Promise.resolve([])), [staff]);
  const [item, setItem] = useState(null);
  const [removing, setRemoving] = useState(null);

  if (it.loading) return <Loading />;
  if (it.error) return <ErrorBox error={it.error} />;
  const d = it.data;
  const editable = staff && !d.booking;
  const days = d.items.reduce((a, x) => ((a[x.day_number] ||= []).push(x), a), {});

  async function setStatus(status) {
    try {
      it.setData(await api.patch(`/itineraries/${d.id}/`, { status }));
      toast(status === "published" ? "Itinerary published. New bookings will use it." : "Itinerary moved to draft.");
    } catch (e) {
      toast(e.message, "error");
    }
  }

  async function remove() {
    try {
      await api.del(`/itinerary-items/${removing.id}/`);
      toast("Item removed.");
      setRemoving(null);
      it.reload();
    } catch (e) {
      toast(e.message, "error");
    }
  }

  return (
    <>
      <PageHeader back="/itineraries" title={d.title}
        subtitle={`${d.package_title} · ${d.destination_name}${d.start_date ? ` · starts ${date(d.start_date)}` : ""}`}
        actions={<>
          <Badge value={d.status} />
          {editable && <Button icon="plus" onClick={() => setItem({})}>Add item</Button>}
          {editable && (d.status === "published"
            ? <Button variant="ghost" onClick={() => setStatus("draft")}>Unpublish</Button>
            : <Button variant="ghost" onClick={() => setStatus("published")}>Publish</Button>)}
          <Button variant="ghost" onClick={() => window.print()}>Print</Button>
        </>} />

      <PlacePhoto src={d.image_url} alt={`${d.package_title}, ${d.destination_name}`} className="detail-hero" />

      {d.confirmation_code && (
        <div className={`confirm-strip ${d.status === "cancelled" ? "cancelled" : ""}`}>
          <div><span>Confirmation code</span><strong className="code-big">{d.confirmation_code}</strong></div>
          <div><span>Booking</span><Link to={`/bookings/${d.booking}`}>{d.booking_reference}</Link></div>
          <div><span>Confirmed</span><strong>{dateTime(d.confirmed_at)}</strong></div>
        </div>
      )}

      {d.items.length === 0 ? (
        <Empty title="No schedule yet" action={editable && <Button icon="plus" onClick={() => setItem({})}>Add the first item</Button>}>
          Add activities, transfers, meals and stays for each day.
        </Empty>
      ) : (
        <ol className="timeline big">
          {Object.entries(days).map(([day, items]) => (
            <li key={day}>
              <span className="tl-day">Day {day}{d.start_date && <small>{date(addDays(d.start_date, day - 1), { weekday: "short", day: "numeric", month: "short" })}</small>}</span>
              <div>
                {items.map((x) => (
                  <div key={x.id} className="tl-item">
                    <div>
                      <strong>{x.start_time ? `${x.start_time.slice(0, 5)} · ` : ""}{x.title}</strong>
                      <span className="muted">{x.kind_label}{x.location ? ` · ${x.location}` : ""}{x.supplier_name ? ` · by ${x.supplier_name}` : ""}</span>
                      {x.description && <p className="small">{x.description}</p>}
                    </div>
                    {editable && (
                      <div className="row-actions">
                        <button className="icon-btn" aria-label={`Edit ${x.title}`} onClick={() => setItem(x)}><Icon name="edit" /></button>
                        <button className="icon-btn" aria-label={`Remove ${x.title}`} onClick={() => setRemoving(x)}><Icon name="x" /></button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </li>
          ))}
        </ol>
      )}
      {item && <ItemForm itinerary={d} item={item} suppliers={suppliers.data || []} onClose={() => setItem(null)} onSaved={() => { setItem(null); it.reload(); }} />}
      {removing && <Confirm title={`Remove “${removing.title}”?`} confirmLabel="Remove item" onClose={() => setRemoving(null)} onConfirm={remove}><p>The item is removed from this plan.</p></Confirm>}
    </>
  );
}

function addDays(iso, n) {
  const dt = new Date(`${iso}T00:00:00`);
  dt.setDate(dt.getDate() + Number(n));
  return dt.toISOString().slice(0, 10);
}

function ItemForm({ itinerary, item, suppliers, onClose, onSaved }) {
  const toast = useToast();
  const f = useForm({ day_number: item.day_number || 1, start_time: item.start_time?.slice(0, 5) || "", kind: item.kind || "activity",
    title: item.title || "", location: item.location || "", description: item.description || "", supplier: item.supplier || "" });
  return (
    <Modal title={item.id ? "Edit item" : "Add item"} onClose={onClose}
      footer={<><Button variant="ghost" onClick={onClose}>Discard</Button>
        <Button busy={f.busy} onClick={() => f.submit(async (v) => {
          const body = { ...v, itinerary: itinerary.id, start_time: v.start_time || null, supplier: v.supplier || null, day_number: Number(v.day_number) };
          if (item.id) await api.patch(`/itinerary-items/${item.id}/`, body);
          else await api.post("/itinerary-items/", body);
          toast(item.id ? "Item updated." : "Item added.");
          onSaved();
        }, toast)}>{item.id ? "Save changes" : "Add item"}</Button></>}>
      <div className="grid-2">
        <Field label="Day" error={f.errors.day_number}><input type="number" min="1" {...f.bind("day_number")} /></Field>
        <Field label="Start time" error={f.errors.start_time}><input type="time" {...f.bind("start_time")} /></Field>
        <Field label="Type" error={f.errors.kind}>
          <select {...f.bind("kind")}>
            {[["activity", "Activity"], ["transfer", "Transfer"], ["accommodation", "Accommodation"], ["meal", "Meal"], ["flight", "Flight"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </Field>
        <Field label="Supplier" error={f.errors.supplier}>
          <select {...f.bind("supplier")}><option value="">None</option>{suppliers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select>
        </Field>
      </div>
      <Field label="Title" error={f.errors.title}><input required {...f.bind("title")} /></Field>
      <Field label="Location" error={f.errors.location}><input {...f.bind("location")} /></Field>
      <Field label="Description" error={f.errors.description}><textarea rows={2} {...f.bind("description")} /></Field>
      {f.errors.itinerary && <p className="field-error">{f.errors.itinerary}</p>}
    </Modal>
  );
}
