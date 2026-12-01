import { useState } from "react";
import { api, date, money } from "../api.js";
import { Badge, Empty, ErrorBox, Link, Loading, PageHeader, Pagination, PlacePhoto, SearchBar, Stepper, can, useAuth, useLoad, usePaged } from "../ui.jsx";

const CATEGORIES = ["Safari", "Beach", "Culture", "Adventure", "City"];

export default function Discovery() {
  const { user } = useAuth();
  const [q, setQ] = useState("");
  const [dest, setDest] = useState(null);
  const [category, setCategory] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [ordering, setOrdering] = useState("title");

  const dests = useLoad(() => api.list("/destinations/", { search: q, ordering: "name" }), [q]);
  const pkgs = usePaged("/packages/", {
    search: dest ? "" : q,
    destination: dest?.id,
    category,
    base_price__lte: maxPrice,
    ordering,
    ...(can(user, "agent", "admin") ? { status: "published" } : {}),
  });

  return (
    <>
      <PageHeader
        title="Discovery"
        subtitle="Search a destination, then pick a package to see its departures and live seat availability."
        actions={can(user, "agent", "admin") && <Link to="/agent?tab=catalog" className="btn btn-ghost">Manage catalog</Link>}
      />
      {can(user, "traveler") && <Stepper current={dest ? 1 : 0} />}

      <SearchBar value={q} onChange={(v) => { setQ(v); setDest(null); }} placeholder="Search destinations, countries or packages">
        <select value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Category">
          <option value="">All trip types</option>
          {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
        </select>
        <select value={maxPrice} onChange={(e) => setMaxPrice(e.target.value)} aria-label="Maximum price">
          <option value="">Any price</option>
          <option value="800">Up to $800</option>
          <option value="1500">Up to $1,500</option>
          <option value="2500">Up to $2,500</option>
        </select>
        <select value={ordering} onChange={(e) => setOrdering(e.target.value)} aria-label="Sort by">
          <option value="title">Sort: name</option>
          <option value="base_price">Price: low to high</option>
          <option value="-base_price">Price: high to low</option>
          <option value="duration_days">Shortest first</option>
        </select>
      </SearchBar>

      <section className="section">
        <div className="section-head">
          <h2>Destinations</h2>
          {dest && <button className="linkish" onClick={() => setDest(null)}>Show all destinations</button>}
        </div>
        <ErrorBox error={dests.error} onRetry={dests.reload} />
        {dests.loading ? <Loading /> : dests.data?.length === 0 ? (
          <Empty title="No destinations match your search">Try Somalia, Kenya or USA.</Empty>
        ) : (
          <div className="dest-strip">
            {dests.data?.map((d) => (
              <button key={d.id} className={`dest-tile ${dest?.id === d.id ? "selected" : ""}`} aria-pressed={dest?.id === d.id}
                onClick={() => setDest(dest?.id === d.id ? null : d)}>
                <PlacePhoto src={d.image_url} alt={`${d.name}, ${d.country}`} className="dest-photo" />
                <strong>{d.name}</strong>
                <span>{d.country}</span>
                <span className="dest-meta">
                  {d.published_package_count} package{d.published_package_count === 1 ? "" : "s"}
                  {d.min_price && <> · from {money(d.min_price)}</>}
                </span>
                {d.status !== "active" && <Badge value={d.status} />}
              </button>
            ))}
          </div>
        )}
      </section>

      <section className="section">
        <div className="section-head">
          <h2>{dest ? `Packages in ${dest.name}` : "All packages"}</h2>
        </div>
        <ErrorBox error={pkgs.error} onRetry={pkgs.reload} />
        {pkgs.loading ? <Loading /> : pkgs.data.results.length === 0 ? (
          <Empty title="No packages found">Clear the filters or choose another destination.</Empty>
        ) : (
          <div className="pkg-grid">
            {pkgs.data.results.map((p) => (
              <Link key={p.id} to={`/packages/${p.id}`} className="pkg-card">
                <PlacePhoto src={p.image_url || p.destination_image_url} alt={`${p.title}, ${p.destination_name}`} className="pkg-photo" />
                <div className="pkg-top">
                  <span className="pkg-cat">{p.category || "Tour"}</span>
                  <span className="pkg-code">{p.code}</span>
                </div>
                <h3>{p.title}</h3>
                <p className="pkg-where">{p.destination_name}, {p.destination_country}</p>
                <p className="pkg-summary">{p.summary}</p>
                <div className="pkg-foot">
                  <div>
                    <strong>{money(p.base_price)}</strong>
                    <span>per person · {p.duration_days} days</span>
                  </div>
                  <div className="pkg-avail">
                    {p.upcoming_departures ? (
                      <>
                        <span>Next {date(p.next_departure, { day: "numeric", month: "short" })}</span>
                        <span className={p.total_available < 10 ? "warn-text" : ""}>{p.total_available} seats open</span>
                      </>
                    ) : <Badge value="closed" label="No open departures" />}
                  </div>
                </div>
              </Link>
            ))}
          </div>
        )}
        <Pagination page={pkgs.page} count={pkgs.data.count} onPage={pkgs.setPage} />
      </section>
    </>
  );
}
