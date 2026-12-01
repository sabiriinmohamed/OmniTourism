import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { api } from "./api.js";

/* ------------------------------------------------------------------ routing */
export function useRoute() {
  const read = () => (window.location.hash.replace(/^#/, "") || "/").split("?");
  const [[path, qs], set] = useState(read);
  useEffect(() => {
    const on = () => {
      set(read());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return { path, query: Object.fromEntries(new URLSearchParams(qs || "")) };
}
export const go = (to) => (window.location.hash = to);
export function Redirect({ to }) {
  useEffect(() => go(to), [to]);
  return null;
}
export function Link({ to, children, ...rest }) {
  return (
    <a href={`#${to}`} {...rest}>
      {children}
    </a>
  );
}

/* ------------------------------------------------------------------ auth ctx */
export const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);
export const can = (user, ...roles) => roles.includes(user?.role);

/* ------------------------------------------------------------------- toasts */
const ToastContext = createContext(() => {});
export const useToast = () => useContext(ToastContext);
export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const push = useCallback((message, tone = "ok") => {
    const id = Math.random();
    setItems((x) => [...x, { id, message, tone }]);
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), 4800);
  }, []);
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={`toast toast-${t.tone}`}>
            <Icon name={t.tone === "error" ? "alert" : "check"} />
            <span>{t.message}</span>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

/* -------------------------------------------------------------------- icons */
const PATHS = {
  compass: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm3.5 5.5-2 5-5 2 2-5 5-2Z",
  ticket: "M4 7h16v3a2 2 0 0 0 0 4v3H4v-3a2 2 0 0 0 0-4V7Zm9 0v10",
  route: "M6 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm12-10a2 2 0 1 0 0-4 2 2 0 0 0 0 4ZM6 15V9a4 4 0 0 1 4-4h4M18 9v6a4 4 0 0 1-4 4h-4",
  console: "M4 5h16v14H4zM4 9h16M9 9v10",
  chart: "M5 19V10m7 9V5m7 14v-6",
  users: "M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm-6 8a6 6 0 0 1 12 0M17 11a3 3 0 1 0-1-5.8M21 19a6 6 0 0 0-4-5.6",
  truck: "M3 7h11v9H3zM14 10h4l3 3v3h-7M7 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm10 0a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z",
  shield: "M12 3 5 6v5c0 4.4 3 8.3 7 10 4-1.7 7-5.6 7-10V6l-7-3Z",
  search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14Zm5-2 4 4",
  plus: "M12 5v14M5 12h14",
  check: "m5 12 4.5 4.5L19 7",
  alert: "M12 8v5m0 3.5v.5M10.3 4.3 2.6 18a2 2 0 0 0 1.7 3h15.4a2 2 0 0 0 1.7-3L13.7 4.3a2 2 0 0 0-3.4 0Z",
  x: "M6 6l12 12M18 6 6 18",
  menu: "M4 7h16M4 12h16M4 17h16",
  logout: "M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10",
  doc: "M7 3h7l5 5v13H7zM14 3v5h5M10 13h6M10 17h6",
  clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-13v4l3 2",
  pin: "M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11Zm0-8.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Z",
  calendar: "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4",
  arrowLeft: "M19 12H5m6-6-6 6 6 6",
  card: "M3 6h18v12H3zM3 10h18M7 15h3",
  edit: "M4 20h4L19 9l-4-4L4 16v4Z",
  globe: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM3 12h18M12 3c2.5 2.5 3.5 6 3.5 9s-1 6.5-3.5 9c-2.5-2.5-3.5-6-3.5-9s1-6.5 3.5-9Z",
};
export function Icon({ name, size = 18, className = "" }) {
  return (
    <svg className={`icon ${className}`} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={PATHS[name] || PATHS.compass} />
    </svg>
  );
}

/* --------------------------------------------------------------- primitives */
export function Button({ variant = "primary", busy, children, icon, className = "", ...rest }) {
  return (
    <button className={`btn btn-${variant} ${className}`} disabled={busy || rest.disabled} {...rest}>
      {busy ? <span className="spinner" aria-hidden="true" /> : icon ? <Icon name={icon} size={16} /> : null}
      <span>{children}</span>
    </button>
  );
}

export function Field({ label, error, hint, children, className = "" }) {
  return (
    <label className={`field ${error ? "has-error" : ""} ${className}`}>
      <span className="field-label">{label}</span>
      {children}
      {error ? <span className="field-error">{Array.isArray(error) ? error.join(" ") : error}</span> : hint ? <span className="field-hint">{hint}</span> : null}
    </label>
  );
}

const TONES = {
  confirmed: "ok", verified: "ok", succeeded: "ok", published: "ok", active: "ok", open: "ok", paid: "ok", Available: "ok", completed: "info", accepted: "ok", converted: "info",
  reserved: "warn", submitted: "info", requested: "warn", issued: "info", pending: "warn", Limited: "warn", draft: "muted", unpaid: "warn", partially_refunded: "warn",
  cancelled: "bad", failed: "bad", rejected: "bad", declined: "bad", expired: "muted", released: "muted", missing: "bad", "Sold out": "bad", suspended: "bad", inactive: "muted", closed: "muted", archived: "muted", refunded: "info", expiring: "warn", valid: "ok", info: "info",
};
export function Badge({ value, label }) {
  if (!value) return null;
  const text = label || String(value).replaceAll("_", " ");
  return <span className={`badge badge-${TONES[value] || "muted"}`}>{text.charAt(0).toUpperCase() + text.slice(1)}</span>;
}

export function PageHeader({ title, subtitle, actions, back }) {
  return (
    <header className="page-header">
      <div>
        {back && (
          <Link to={back} className="back-link">
            <Icon name="arrowLeft" size={16} /> Back
          </Link>
        )}
        <h1>{title}</h1>
        {subtitle && <p className="page-sub">{subtitle}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export function Empty({ title, children, action }) {
  return (
    <div className="empty">
      <img src="/omniteckno-mark.png" alt="" width="48" height="48" />
      <h3>{title}</h3>
      {children && <p>{children}</p>}
      {action}
    </div>
  );
}

export function Loading({ label = "Loading" }) {
  return (
    <div className="loading" role="status">
      <span className="spinner dark" /> {label}…
    </div>
  );
}

export function ErrorBox({ error, onRetry }) {
  if (!error) return null;
  return (
    <div className={`alert ${error.status === 403 ? "alert-lock" : "alert-bad"}`} role="alert">
      <Icon name={error.status === 403 ? "shield" : "alert"} />
      <div>
        <strong>{error.status === 403 ? "You don't have access to this" : "Something went wrong"}</strong>
        <p>{error.message}</p>
      </div>
      {onRetry && <Button variant="ghost" onClick={onRetry}>Try again</Button>}
    </div>
  );
}

export function Modal({ title, onClose, children, footer, wide }) {
  const ref = useRef(null);
  useEffect(() => {
    const prev = document.activeElement;
    ref.current?.querySelector("input,select,textarea,button")?.focus();
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      prev?.focus?.();
    };
  }, [onClose]);
  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal ${wide ? "modal-wide" : ""}`} role="dialog" aria-modal="true" aria-label={title} ref={ref}>
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Close">
            <Icon name="x" />
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

export function Confirm({ title, children, confirmLabel, tone = "danger", onConfirm, onClose, busy }) {
  return (
    <Modal title={title} onClose={onClose}
      footer={<>
        <Button variant="ghost" onClick={onClose}>Keep it</Button>
        <Button variant={tone} busy={busy} onClick={onConfirm}>{confirmLabel}</Button>
      </>}>
      {children}
    </Modal>
  );
}

export function Pagination({ page, count, pageSize = 10, onPage }) {
  const pages = Math.max(1, Math.ceil(count / pageSize));
  if (count <= pageSize) return <p className="pager-note">{count} record{count === 1 ? "" : "s"}</p>;
  return (
    <nav className="pager" aria-label="Pagination">
      <span>{(page - 1) * pageSize + 1}–{Math.min(page * pageSize, count)} of {count}</span>
      <Button variant="ghost" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</Button>
      <span className="pager-page">Page {page} of {pages}</span>
      <Button variant="ghost" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</Button>
    </nav>
  );
}

export function SearchBar({ value, onChange, placeholder, children }) {
  const [v, setV] = useState(value || "");
  useEffect(() => setV(value || ""), [value]);
  useEffect(() => {
    const t = setTimeout(() => v !== (value || "") && onChange(v), 350);
    return () => clearTimeout(t);
  }, [v]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="filters">
      <div className="search">
        <Icon name="search" />
        <input type="search" value={v} placeholder={placeholder} aria-label={placeholder} onChange={(e) => setV(e.target.value)} />
      </div>
      {children}
    </div>
  );
}

/** Paginated list loader bound to an API path + filters. */
export function usePaged(path, filters = {}, deps = []) {
  const [page, setPage] = useState(1);
  const [state, setState] = useState({ loading: true, error: null, data: { results: [], count: 0 } });
  const key = JSON.stringify(filters);
  const load = useCallback(async () => {
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const data = await api.get(path, { ...filters, page });
      setState({ loading: false, error: null, data: data.results ? data : { results: data, count: data.length } });
    } catch (e) {
      if (e.status === 404 && page > 1) setPage(1);
      setState((s) => ({ ...s, loading: false, error: e }));
    }
  }, [path, key, page, ...deps]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    setPage(1);
  }, [key]);
  useEffect(() => {
    load();
  }, [load]);
  return { ...state, page, setPage, reload: load };
}

export function useLoad(fn, deps = []) {
  const [state, setState] = useState({ loading: true, error: null, data: null });
  const load = useCallback(async () => {
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      setState({ loading: false, error: null, data: await fn() });
    } catch (e) {
      setState({ loading: false, error: e, data: null });
    }
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    load();
  }, [load]);
  return { ...state, reload: load, setData: (d) => setState((s) => ({ ...s, data: d })) };
}

/** Form state with server field errors. */
export function useForm(initial) {
  const [values, setValues] = useState(initial);
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);
  const bind = (name, type) => ({
    name,
    value: type === "checkbox" ? undefined : values[name] ?? "",
    checked: type === "checkbox" ? !!values[name] : undefined,
    onChange: (e) => {
      const v = type === "checkbox" ? e.target.checked : e.target.value;
      setValues((x) => ({ ...x, [name]: v }));
      if (errors[name]) setErrors((x) => ({ ...x, [name]: undefined }));
    },
    "aria-invalid": errors[name] ? "true" : undefined,
  });
  async function submit(fn, toast) {
    setBusy(true);
    setErrors({});
    try {
      return await fn(values);
    } catch (e) {
      setErrors(e.fields || {});
      toast?.(e.message, "error");
      return undefined;
    } finally {
      setBusy(false);
    }
  }
  return { values, setValues, errors, setErrors, busy, bind, submit };
}

/* ------------------------------------------------- signature: seat meter */
// Seats drawn as the shield "petals" from the OmniTeckno mark.
export function SeatMeter({ capacity, booked, held = 0, mine = 0, compact }) {
  const max = compact ? 24 : 60;
  const scale = capacity > max ? max / capacity : 1;
  const n = Math.round(capacity * scale);
  const b = Math.round(booked * scale);
  const h = Math.round(held * scale);
  const m = Math.round(mine * scale);
  const free = Math.max(0, capacity - booked - held);
  return (
    <div className={`seat-meter ${compact ? "compact" : ""}`} role="img"
      aria-label={`${free} of ${capacity} seats free, ${booked} booked, ${held} on hold`}>
      <div className="seat-row">
        {Array.from({ length: n }).map((_, i) => {
          const cls = i < b ? "booked" : i < b + h - m ? "held" : i < b + h ? "mine" : "free";
          return (
            <svg key={i} className={`seat ${cls}`} viewBox="0 0 20 22" aria-hidden="true">
              <path d="M10 1.5 2.5 4.6v6.1c0 4.6 3.1 8.6 7.5 10 4.4-1.4 7.5-5.4 7.5-10V4.6L10 1.5Z" />
            </svg>
          );
        })}
      </div>
      {!compact && (
        <div className="seat-legend">
          <span><i className="dot booked" /> Booked {booked}</span>
          <span><i className="dot held" /> On hold {held - mine}</span>
          {mine > 0 && <span><i className="dot mine" /> Your hold {mine}</span>}
          <span><i className="dot free" /> Free {free}</span>
          {scale < 1 && <span className="muted">1 shield ≈ {(1 / scale).toFixed(1)} seats</span>}
        </div>
      )}
    </div>
  );
}

export const STEPS = ["Search destination", "Select package", "Check seats", "Quote", "Reserve", "Payment", "Itinerary confirmed"];
export function Stepper({ current }) {
  return (
    <>
    <p className="step-caption">Step {Math.min(current + 1, 7)} of 7 · {STEPS[Math.min(current, 6)]}</p>
    <ol className="stepper" aria-label="Booking progress">
      {STEPS.map((s, i) => (
        <li key={s} className={i < current ? "done" : i === current ? "current" : ""} aria-current={i === current ? "step" : undefined}>
          <span className="step-num">{i < current ? <Icon name="check" size={14} /> : i + 1}</span>
          <span className="step-label">{s}</span>
        </li>
      ))}
    </ol>
    </>
  );
}

export function Countdown({ until, onExpire }) {
  const [left, setLeft] = useState(() => Math.max(0, Math.floor((new Date(until) - Date.now()) / 1000)));
  useEffect(() => {
    const t = setInterval(() => {
      const s = Math.max(0, Math.floor((new Date(until) - Date.now()) / 1000));
      setLeft(s);
      if (s === 0) {
        clearInterval(t);
        onExpire?.();
      }
    }, 1000);
    return () => clearInterval(t);
  }, [until]); // eslint-disable-line react-hooks/exhaustive-deps
  const mm = String(Math.floor(left / 60)).padStart(2, "0");
  const ss = String(left % 60).padStart(2, "0");
  return <span className={`countdown ${left < 120 ? "urgent" : ""}`}><Icon name="clock" size={15} /> {mm}:{ss}</span>;
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} className={value === t.id ? "active" : ""} onClick={() => onChange(t.id)}>
          {t.label}
          {t.count !== undefined && <span className="tab-count">{t.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Stat({ label, value, note, tone }) {
  return (
    <div className={`stat ${tone ? `stat-${tone}` : ""}`}>
      <span className="stat-label">{label}</span>
      <strong className="stat-value">{value}</strong>
      {note && <span className="stat-note">{note}</span>}
    </div>
  );
}

/** Photo of a destination or package. Falls back to a branded gradient when
 *  there is no image_url or the image fails to load (e.g. offline). */
export function PlacePhoto({ src, alt = "", className = "" }) {
  const [failed, setFailed] = useState(false);
  if (!src || failed) return <div className={`place-photo place-photo-empty ${className}`} aria-hidden="true" />;
  return <img className={`place-photo ${className}`} src={src} alt={alt} loading="lazy" decoding="async"
    referrerPolicy="no-referrer" onError={() => setFailed(true)} />;
}
