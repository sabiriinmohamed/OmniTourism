import { useState } from "react";
import { api } from "../api.js";
import { Button, Confirm, Empty, ErrorBox, Field, Icon, Loading, Modal, Pagination, SearchBar, useForm, usePaged, useToast } from "../ui.jsx";

/**
 * Generic searchable, filterable, paginated table with create/edit forms.
 * fields: [{ name, label, type: text|number|date|select|textarea|multi|json, options, required, hint, span }]
 */
export default function Crud({
  path, noun, columns, fields, filters = [], defaults = {}, ordering, canCreate = true, canEdit = true, canDelete = false,
  rowActions, toBody = (v) => v, fromRow = (r) => r, searchPlaceholder, extraParams = {}, emptyText,
}) {
  const toast = useToast();
  const [search, setSearch] = useState("");
  const [f, setF] = useState(Object.fromEntries(filters.map((x) => [x.name, ""])));
  const list = usePaged(path, { search, ordering, ...f, ...extraParams });
  const [editing, setEditing] = useState(null);
  const [removing, setRemoving] = useState(null);

  return (
    <div className="crud">
      <SearchBar value={search} onChange={setSearch} placeholder={searchPlaceholder || `Search ${noun}s`}>
        {filters.map((x) => (
          <select key={x.name} value={f[x.name]} aria-label={x.label} onChange={(e) => setF((s) => ({ ...s, [x.name]: e.target.value }))}>
            <option value="">{x.label}: all</option>
            {x.options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        ))}
        {canCreate && <Button icon="plus" onClick={() => setEditing({})}>Add {noun}</Button>}
      </SearchBar>
      <ErrorBox error={list.error} onRetry={list.reload} />
      {list.loading ? <Loading /> : list.data.results.length === 0 ? (
        <Empty title={`No ${noun}s found`}>{emptyText || "Adjust the search or filters, or add a new one."}</Empty>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead><tr>{columns.map((c) => <th key={c.label}>{c.label}</th>)}<th /></tr></thead>
            <tbody>
              {list.data.results.map((row) => (
                <tr key={row.id}>
                  {columns.map((c) => <td key={c.label}>{c.render ? c.render(row) : row[c.key] ?? "—"}</td>)}
                  <td className="row-actions">
                    {rowActions?.(row, list.reload)}
                    {canEdit && <button className="icon-btn" aria-label={`Edit ${noun}`} onClick={() => setEditing(row)}><Icon name="edit" /></button>}
                    {canDelete && <button className="icon-btn" aria-label={`Delete ${noun}`} onClick={() => setRemoving(row)}><Icon name="x" /></button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Pagination page={list.page} count={list.data.count} onPage={list.setPage} />
      {editing && (
        <CrudForm path={path} noun={noun} fields={fields} row={editing.id ? fromRow(editing) : { ...defaults }} id={editing.id}
          toBody={toBody} onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); list.reload(); }} />
      )}
      {removing && (
        <Confirm title={`Delete this ${noun}?`} confirmLabel={`Delete ${noun}`} onClose={() => setRemoving(null)}
          onConfirm={async () => {
            try {
              await api.del(`${path}${removing.id}/`);
              toast(`${noun[0].toUpperCase() + noun.slice(1)} deleted.`);
              setRemoving(null);
              list.reload();
            } catch (e) {
              toast(e.message, "error");
              setRemoving(null);
            }
          }}>
          <p>This permanently removes the record. Records already used by bookings are protected and can't be deleted.</p>
        </Confirm>
      )}
    </div>
  );
}

function CrudForm({ path, noun, fields, row, id, toBody, onClose, onSaved }) {
  const toast = useToast();
  const init = Object.fromEntries(fields.map((x) => [x.name, row[x.name] ?? (x.type === "multi" ? [] : x.type === "json" ? "" : "")]));
  fields.filter((x) => x.type === "json").forEach((x) => (init[x.name] = row[x.name] ? JSON.stringify(row[x.name], null, 1) : x.placeholder || ""));
  const form = useForm(init);
  const save = () => form.submit(async (v) => {
    const body = { ...v };
    for (const x of fields) {
      if (x.type === "json") {
        try {
          body[x.name] = JSON.parse(v[x.name] || "[]");
        } catch {
          const err = { message: `${x.label} must be valid JSON.`, fields: { [x.name]: ["Invalid JSON."] } };
          throw err;
        }
      }
      if ((x.type === "date" || x.type === "number" || x.nullable) && body[x.name] === "") body[x.name] = null;
      if (x.readOnlyOnEdit && id) delete body[x.name];
    }
    const out = toBody(body);
    if (id) await api.patch(`${path}${id}/`, out);
    else await api.post(path, out);
    toast(id ? `${cap(noun)} updated.` : `${cap(noun)} created.`);
    onSaved();
  }, toast);

  return (
    <Modal title={id ? `Edit ${noun}` : `Add ${noun}`} onClose={onClose} wide
      footer={<><Button variant="ghost" onClick={onClose}>Discard</Button><Button busy={form.busy} onClick={save}>{id ? "Save changes" : `Add ${noun}`}</Button></>}>
      <form className="grid-2" onSubmit={(e) => { e.preventDefault(); save(); }}>
        {fields.filter((x) => !(x.readOnlyOnEdit && id) && !(x.createOnly === false && !id)).map((x) => (
          <Field key={x.name} label={x.label} error={form.errors[x.name]} hint={x.hint} className={x.span || x.type === "textarea" || x.type === "json" || x.type === "multi" ? "span-2" : ""}>
            {x.type === "select" ? (
              <select required={x.required} {...form.bind(x.name)}>
                <option value="">{x.placeholder || "Choose…"}</option>
                {(typeof x.options === "function" ? x.options() : x.options).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            ) : x.type === "textarea" || x.type === "json" ? (
              <textarea rows={x.type === "json" ? 5 : 3} className={x.type === "json" ? "mono" : ""} required={x.required} {...form.bind(x.name)} />
            ) : x.type === "multi" ? (
              <div className="chips">
                {x.options.map(([v, l]) => {
                  const on = form.values[x.name]?.includes(v);
                  return (
                    <button type="button" key={v} className={`chip ${on ? "on" : ""}`} aria-pressed={on}
                      onClick={() => form.setValues((s) => ({ ...s, [x.name]: on ? s[x.name].filter((y) => y !== v) : [...(s[x.name] || []), v] }))}>
                      {on && <Icon name="check" size={13} />} {l}
                    </button>
                  );
                })}
              </div>
            ) : (
              <input type={x.type || "text"} required={x.required} step={x.step} min={x.min} {...form.bind(x.name)} />
            )}
          </Field>
        ))}
        <button type="submit" hidden />
      </form>
    </Modal>
  );
}

const cap = (s) => s[0].toUpperCase() + s.slice(1);
