// Best next buy screen.
//
// GET /api/outfits/best_next_buy/ -> { suggestions: [{ category, color, new_outfits }] }
// The backend (v1) tries every category x basic color the user doesn't own
// and counts how many more outfits it would unlock, then returns the top 3.
// It's brute force, so it can take a few seconds -- hence the loading state.
// An empty list means nothing the user could buy would unlock new outfits
// (usually because the closet is too small), so we ask for more items.

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import apiClient from "../api/client";

const CATEGORY_LABELS = {
  TOP: "Top",
  BOTTOM: "Bottom",
  SHOES: "Shoes",
  OUTERWEAR: "Outerwear",
  ACCESSORY: "Accessory",
  SOCKS: "Socks",
};

function capitalize(str) {
  if (!str) return "";
  return str.charAt(0).toUpperCase() + str.slice(1);
}

function SuggestionCard({ suggestion, rank }) {
  const categoryLabel = CATEGORY_LABELS[suggestion.category] ?? capitalize(String(suggestion.category).toLowerCase());
  const color = suggestion.color ?? "";
  const count = suggestion.new_outfits;

  return (
    <article className="buy-card">
      <span className="buy-card-rank">#{rank}</span>
      {/* The color names are plain CSS color words (black, navy, beige...);
          anything the browser doesn't know just shows the neutral fill. */}
      <div className="buy-card-swatch" style={color ? { backgroundColor: color } : undefined} aria-hidden="true" />
      <div className="buy-card-body">
        <p className="buy-card-title">
          {capitalize(color)} {categoryLabel}
        </p>
        <p className="buy-card-unlock">
          Unlocks <strong>{count}</strong> new outfit{count === 1 ? "" : "s"}
        </p>
      </div>
    </article>
  );
}

export default function BestNextBuy() {
  const [status, setStatus] = useState("loading"); // "loading" | "ready" | "error"
  const [suggestions, setSuggestions] = useState([]);
  const [attempt, setAttempt] = useState(0); // bump to retry

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");

    apiClient
      .get("/outfits/best_next_buy/")
      .then((res) => {
        if (cancelled) return;
        const list = Array.isArray(res.data?.suggestions) ? res.data.suggestions : [];
        setSuggestions(list.slice(0, 3));
        setStatus("ready");
      })
      .catch((err) => {
        if (cancelled) return;
        console.error("Failed to load best next buy:", err);
        setStatus("error");
      });

    return () => {
      cancelled = true;
    };
  }, [attempt]);

  return (
    <div>
      <div className="closet-header">
        <h1>Best next buy</h1>
      </div>
      <p className="upload-subtitle buy-subtitle">
        The pieces that would unlock the most new outfits with what's already in your closet.
      </p>

      {status === "loading" && (
        <div className="upload-progress" role="status" aria-live="polite">
          <span className="upload-spinner" aria-hidden="true" />
          <span>Working out what to buy next — this can take a few seconds…</span>
        </div>
      )}

      {status === "error" && (
        <div>
          <p className="closet-status closet-status-error">
            Couldn't load suggestions. Make sure the backend is running and VITE_API_TOKEN is set (see
            src/api/client.js).
          </p>
          <button type="button" className="upload-secondary-btn" onClick={() => setAttempt((n) => n + 1)}>
            Try again
          </button>
        </div>
      )}

      {status === "ready" && suggestions.length === 0 && (
        <div className="closet-empty">
          <p>Add more items to your closet first.</p>
          <p className="closet-empty-sub">
            Suggestions show up once you have a few tops, bottoms or shoes to build outfits from.
          </p>
          <Link to="/upload" className="closet-empty-cta">
            Add an item
          </Link>
        </div>
      )}

      {status === "ready" && suggestions.length > 0 && (
        <div className="buy-grid">
          {suggestions.map((s, i) => (
            <SuggestionCard key={`${s.category}-${s.color}`} suggestion={s} rank={i + 1} />
          ))}
        </div>
      )}
    </div>
  );
}
