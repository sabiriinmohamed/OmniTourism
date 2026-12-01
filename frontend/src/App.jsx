import { useEffect, useState } from "react";
import { api, login, logout, session } from "./api.js";
import { AuthContext, Button, Field, Icon, Link, ToastProvider, can, go, useForm, useRoute, useToast } from "./ui.jsx";
import Discovery from "./pages/Discovery.jsx";
import PackageDetail from "./pages/PackageDetail.jsx";
import BookingFlow from "./pages/BookingFlow.jsx";
import Bookings, { BookingDetail } from "./pages/Bookings.jsx";
import Itineraries, { ItineraryDetail } from "./pages/Itineraries.jsx";
import AgentConsole from "./pages/AgentConsole.jsx";
import Travelers from "./pages/Travelers.jsx";
import Reports from "./pages/Reports.jsx";
import SupplierPortal from "./pages/SupplierPortal.jsx";
import Admin from "./pages/Admin.jsx";
import { TravelScene } from "./scene.jsx";

const NAV = [
  { to: "/", label: "Discovery", icon: "compass", roles: ["traveler", "agent", "admin", "supplier"] },
  { to: "/bookings", label: "Bookings", icon: "ticket", roles: ["traveler", "agent", "admin"] },
  { to: "/itineraries", label: "Itineraries", icon: "route", roles: ["traveler", "agent", "admin", "supplier"] },
  { to: "/travelers", label: "Travelers", icon: "users", roles: ["traveler", "agent", "admin"] },
  { to: "/agent", label: "Agent console", icon: "console", roles: ["agent", "admin"] },
  { to: "/supplier", label: "Supplier portal", icon: "truck", roles: ["supplier", "admin"] },
  { to: "/reports", label: "Reports", icon: "chart", roles: ["traveler", "agent", "admin", "supplier"] },
  { to: "/admin", label: "Administration", icon: "shield", roles: ["admin"] },
];

function route(path, user) {
  const seg = path.split("/").filter(Boolean);
  const deny = <Forbidden />;
  switch (seg[0]) {
    case undefined:
      return <Discovery />;
    case "packages":
      return <PackageDetail id={seg[1]} />;
    case "book":
      return can(user, "traveler", "agent", "admin") ? <BookingFlow /> : deny;
    case "bookings":
      if (!can(user, "traveler", "agent", "admin")) return deny;
      return seg[1] ? <BookingDetail id={seg[1]} /> : <Bookings />;
    case "itineraries":
      return seg[1] ? <ItineraryDetail id={seg[1]} /> : <Itineraries />;
    case "travelers":
      return can(user, "traveler", "agent", "admin") ? <Travelers /> : deny;
    case "agent":
      return can(user, "agent", "admin") ? <AgentConsole /> : deny;
    case "supplier":
      return can(user, "supplier", "admin") ? <SupplierPortal /> : deny;
    case "reports":
      return <Reports />;
    case "admin":
      return can(user, "admin") ? <Admin /> : deny;
    default:
      return <NotFound />;
  }
}

function Forbidden() {
  return (
    <div className="center-msg">
      <Icon name="shield" size={40} />
      <h1>You don't have access to this page</h1>
      <p>Your role doesn't include this module. Ask an administrator if you need access.</p>
      <Link to="/" className="btn btn-primary">Go to Discovery</Link>
    </div>
  );
}
function NotFound() {
  return (
    <div className="center-msg">
      <h1>Page not found</h1>
      <p>The link may be out of date.</p>
      <Link to="/" className="btn btn-primary">Go to Discovery</Link>
    </div>
  );
}

function Login({ onLogin }) {
  const toast = useToast();
  const f = useForm({ username: "", password: "" });
  const [mode, setMode] = useState("login");
  const r = useForm({ username: "", email: "", first_name: "", last_name: "", password: "" });

  const Plane = () => (
    <svg className="pass-plane" viewBox="-24 -22 48 44" aria-hidden="true"><path transform="scale(-1 1)" d="M-22 0l14-3 10-18h6l-5 17 15-3 5-7h4l-2 10 2 10h-4l-5-7-15-3 5 17h-6L-8 3z" /></svg>
  );

  return (
    <div className="login">
      <section className="login-scene">
        <TravelScene />
        <img src="/omniteckno-logo.png" alt="OmniTeckno" className="login-logo" />
        <div className="login-pitch">
          <h1>OmniTourism</h1>
          <p>Plan, book and confirm trips across Somalia, Kenya and the USA — live seats, instant quotes and confirmed day-by-day itineraries.</p>
        </div>
      </section>

      <section className="login-panel">
        <div className="pass">
          <div className="pass-head">
            <span className="pass-brand"><img src="/omniteckno-mark.png" alt="" width="26" height="26" /> OmniTourism</span>
            <span className="pass-kind">Boarding pass</span>
          </div>
          <div className="pass-route" aria-label="Featured route: Mogadishu, Nairobi, New York">
            <div><strong>MGQ</strong><span>Mogadishu</span></div>
            <Plane />
            <div><strong>NBO</strong><span>Nairobi</span></div>
            <Plane />
            <div><strong>JFK</strong><span>New York</span></div>
          </div>
          <div className="pass-tear" aria-hidden="true" />

          {mode === "login" ? (
            <form
              className="pass-body"
              onSubmit={(e) => {
                e.preventDefault();
                f.submit(async (v) => onLogin(await login(v.username.trim(), v.password)), toast);
              }}
            >
              <h2>Sign in</h2>
              <p className="muted">Pick up where your trip left off.</p>
              <Field label="Username or email" error={f.errors.username}>
                <input autoComplete="username" required {...f.bind("username")} />
              </Field>
              <Field label="Password" error={f.errors.password}>
                <input type="password" autoComplete="current-password" required {...f.bind("password")} />
              </Field>
              <Button type="submit" busy={f.busy} className="btn-block">Sign in</Button>
              <p className="switch">
                New traveler? <button type="button" className="linkish" onClick={() => setMode("register")}>Create an account</button>
              </p>
            </form>
          ) : (
            <form
              className="pass-body"
              onSubmit={(e) => {
                e.preventDefault();
                r.submit(async (v) => {
                  await api.post("/auth/register/", v);
                  toast("Account created. Signing you in…");
                  onLogin(await login(v.username, v.password));
                }, toast);
              }}
            >
              <h2>Create traveler account</h2>
              <div className="grid-2">
                <Field label="First name" error={r.errors.first_name}><input required {...r.bind("first_name")} /></Field>
                <Field label="Last name" error={r.errors.last_name}><input required {...r.bind("last_name")} /></Field>
              </div>
              <Field label="Email" error={r.errors.email}><input type="email" required {...r.bind("email")} /></Field>
              <Field label="Username" error={r.errors.username}><input required autoComplete="username" {...r.bind("username")} /></Field>
              <Field label="Password" error={r.errors.password} hint="At least 8 characters, not only numbers.">
                <input type="password" required autoComplete="new-password" {...r.bind("password")} />
              </Field>
              <Button type="submit" busy={r.busy} className="btn-block">Create account</Button>
              <p className="switch">
                Have an account? <button type="button" className="linkish" onClick={() => setMode("login")}>Sign in</button>
              </p>
            </form>
          )}

          <div className="pass-stub">
            <div className="barcode" aria-hidden="true" />
          </div>
        </div>
      </section>
    </div>
  );
}

function Shell({ user, onLogout, children, path }) {
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(false), [path]);
  const items = NAV.filter((n) => n.roles.includes(user.role));
  const active = (to) => (to === "/" ? path === "/" || path.startsWith("/packages") || path === "/book" : path.startsWith(to));
  return (
    <div className={`shell ${open ? "nav-open" : ""}`}>
      <a href="#main" className="skip">Skip to content</a>
      <aside className="sidebar">
        <div className="sidebar-top">
          <Link to="/" className="brand" aria-label="OmniTourism home">
            <img src="/omniteckno-logo.png" alt="OmniTeckno" />
          </Link>
          <span className="product">OmniTourism</span>
        </div>
        <nav aria-label="Main">
          {items.map((n) => (
            <Link key={n.to} to={n.to} className={`nav-item ${active(n.to) ? "active" : ""}`} aria-current={active(n.to) ? "page" : undefined}>
              <Icon name={n.icon} /> {n.label}
            </Link>
          ))}
        </nav>
        <div className="sidebar-user">
          <div className="avatar" aria-hidden="true">{(user.first_name || user.username)[0].toUpperCase()}</div>
          <div className="who">
            <strong>{user.first_name ? `${user.first_name} ${user.last_name}` : user.username}</strong>
            <span>{user.role_label}</span>
          </div>
          <button className="icon-btn light" onClick={onLogout} aria-label="Sign out" title="Sign out">
            <Icon name="logout" />
          </button>
        </div>
      </aside>
      <div className="topbar">
        <button className="icon-btn light" onClick={() => setOpen((o) => !o)} aria-label="Open menu" aria-expanded={open}>
          <Icon name="menu" />
        </button>
        <img src="/omniteckno-logo.png" alt="OmniTeckno" className="topbar-logo" />
        <span className="topbar-role">{user.role_label}</span>
      </div>
      <div className="scrim" onClick={() => setOpen(false)} />
      <main id="main" className="main" tabIndex={-1}>
        {children}
      </main>
    </div>
  );
}

function Root() {
  const toast = useToast();
  const { path } = useRoute();
  const [user, setUser] = useState(() => session.get()?.user || null);
  const [checking, setChecking] = useState(!!session.get());

  useEffect(() => {
    // Re-validate the session on load so a refreshed page restores state from the server.
    if (!session.get()) return setChecking(false);
    api.get("/me/")
      .then((me) => {
        setUser(me);
        session.set({ ...session.get(), user: me });
      })
      .catch(() => setUser(null))
      .finally(() => setChecking(false));
  }, []);
  useEffect(() => {
    const out = () => {
      setUser(null);
      toast("Your session expired. Please sign in again.", "error");
    };
    window.addEventListener("omni:logout", out);
    return () => window.removeEventListener("omni:logout", out);
  }, [toast]);

  if (checking) return <div className="boot"><img src="/omniteckno-mark.png" alt="" width="56" /></div>;
  if (!user) return <Login onLogin={(u) => { setUser(u); toast(`Welcome, ${u.first_name || u.username}.`); }} />;

  return (
    <AuthContext.Provider value={{ user, setUser }}>
      <Shell user={user} path={path} onLogout={async () => {
        await logout();
        setUser(null);
        go("/");
      }}>
        {route(path, user)}
      </Shell>
    </AuthContext.Provider>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <Root />
    </ToastProvider>
  );
}
