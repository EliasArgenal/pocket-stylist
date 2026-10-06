// TODO (Irineo): Home / closet overview screen.
// Should list the user's tagged clothing items — fetch from
// /api/closet/items/ via apiClient once the backend endpoint exists.

import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import apiClient from "../api/client";

function capitalize(str) {
  if (!str) return "";
  return str.charAt(0).toUpperCase() + str.slice(1);
}

function ClosetCard({ item }) {
  const imageUrl = item.processed_image_url || item.image_url;
  const title = [item.color && capitalize(item.color), item.category_display]
    .filter(Boolean)
    .join(" ");
  
  return (
    <article className="closet-card">
      <div className="closet-card-swatch"> 
        {imageUrl ? (
          <img
            src={imageUrl}
            alt={title || "Clothing item"}
            className="closet-card-image"
          />
        ) : (
          <span className="closet-card-image-fallback">No image</span>
        )}
      </div>
      <div className="closet-card-body">
        <p className="closet-card-name">{title || "Untitled item"}</p>
        <p className="closet-card-meta">
          {item.category_display}
          {item.pattern && (
            <>
              <span className="dot">·</span>
              {capitalize(item.pattern)}
            </>
          )}
        </p>
        {item.brand && <p className="closet-card-meta">{item.brand}</p>}
        {item.notes && <p className="closet-card-notes">{item.notes}</p>}
      </div>
    </article>
  );
}



export default function Home() {
  const [items, setItems] = useState([]);
  const [status, setStatus] = useState("loading"); // "loading" | "ready" | "error"
  const [categoryFilter, setCategoryFilter] = useState(""); // "" = all
  const [colorFilter, setColorFilter] = useState("");

  useEffect(() => {
    let cancelled = false;

    apiClient
      .get("/closet/items/")
      .then((res) => {
        if (cancelled) return;
        // DRF's PageNumberPagination wraps results as
        // { count, next, previous, results }. Fall back to a plain
        // array in case pagination ever gets turned off.
        const data = Array.isArray(res.data) ? res.data : res.data.results ?? [];
        setItems(data);
        setStatus("ready");
      })
      .catch((err) => {
        console.error("Failed to load closet items:", err);
        if (!cancelled) setStatus("error");
      });

    return () => {
      cancelled = true;
    };
  }, []);

  // Distinct categories actually present in the closet, in first-seen
  // order — [value, display label] pairs, sourced straight from
  // whatever the server tagged each item with.
  const categoryOptions = useMemo(() => {
    const seen = new Map();
    items.forEach((item) => {
      if (item.category && !seen.has(item.category)) {
        seen.set(item.category, item.category_display ?? item.category);
      }
    });
    return Array.from(seen.entries());
  }, [items]);

  const filteredItems = useMemo(() => {
    const colorQuery = colorFilter.trim().toLowerCase();
    return items.filter((item) => {
      const matchesCategory = !categoryFilter || item.category === categoryFilter;
      const matchesColor = !colorQuery || (item.color ?? "").toLowerCase().includes(colorQuery);
      return matchesCategory && matchesColor;
    });
  }, [items, categoryFilter, colorFilter]);

  const hasActiveFilters = categoryFilter !== "" || colorFilter.trim() !== "";

  function clearFilters() {
    setCategoryFilter("");
    setColorFilter("");
  }

  return (
    <div>
      <div className="closet-header">
        <h1>Your Closet</h1>
        <span className="closet-count">
          {status === "ready"
            ? hasActiveFilters
              ? `${filteredItems.length} of ${items.length} items`
              : `${items.length} items`
            : ""}
        </span>
      </div>

      {status === "ready" && items.length > 0 && (
        <div className="closet-filters">
          <div className="closet-filter-field">
            <label htmlFor="closet-filter-category">Category</label>
            <select
              id="closet-filter-category"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
            >
              <option value="">All categories</option>
              {categoryOptions.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </div>

          <div className="closet-filter-field">
            <label htmlFor="closet-filter-color">Color</label>
            <input
              id="closet-filter-color"
              type="text"
              placeholder="e.g. navy"
              value={colorFilter}
              onChange={(e) => setColorFilter(e.target.value)}
            />
          </div>

          {hasActiveFilters && (
            <button type="button" className="closet-filter-clear" onClick={clearFilters}>
              Clear filters
            </button>
          )}
        </div>
      )}

      {status === "loading" && <p className="closet-status">Loading your closet…</p>}

      {status === "error" && (
        <p className="closet-status closet-status-error">
          Couldn't load your closet. Make sure the backend is running and
          VITE_API_TOKEN is set (see src/api/client.js).
        </p>
      )}

      {status === "ready" && items.length === 0 && (
        <div className="closet-empty">
          <p className="closet-empty-title">Your closet is empty</p>
          <p className="closet-empty-text">
            Add your first piece and we'll take care of background removal
            and tagging for you.
          </p>
          <Link to="/upload" className="closet-empty-cta">
            Upload your first item
          </Link>
        </div>
      )}

      {status === "ready" && items.length > 0 && filteredItems.length === 0 && (
        <div className="closet-empty">
          <p className="closet-empty-title">No items match your filters</p>
          <p className="closet-empty-text">
            Try a different category or color, or clear your filters.
          </p>
          <button
            type="button"
            className="closet-empty-cta closet-empty-cta-button"
            onClick={clearFilters}
          >
            Clear filters
          </button>
        </div>
      )}

      {status === "ready" && filteredItems.length > 0 && (
        <div className="closet-grid">
          {filteredItems.map((item) => (
            <ClosetCard key={item.id} item={item} />
          ))}
        </div>
      )}
    </div>
  );
}
