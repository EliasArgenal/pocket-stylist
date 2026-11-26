// Best next buy screen.
//
// GET /api/outfits/best_next_buy/
//   -> { suggestions: [{ category, item_type, color, new_outfits }] }
// One suggestion per category (Top, Bottom, Shoes, Outerwear), each saying
// which item to buy (e.g. "White sneakers") and how many new outfits it
// unlocks. The page always shows one card per category, in that order; a
// category the backend sent nothing for gets a muted "nothing to suggest" card.
// An empty list means nothing the user could buy would unlock new outfits
// (usually because the closet is too small), so we ask for more items.
//
// Mock data: the per-category endpoint (Elias) wasn't in main when this was
// written. Set VITE_MOCK_BEST_NEXT_BUY=true in frontend/.env to show the
// sample response below instead of calling the API.

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import apiClient from "../api/client";
import { typeLabel } from "../itemTypes";

const USE_MOCK = import.meta.env.VITE_MOCK_BEST_NEXT_BUY === "true";

const MOCK_SUGGESTIONS = [
  { category: "TOP", item_type: "HOODIE", color: "gray", new_outfits: 12 },
  { category: "BOTTOM", item_type: "JEANS", color: "navy", new_outfits: 9 },
  { category: "SHOES", item_type: "SNEAKERS", color: "white", new_outfits: 15 },
  { category: "OUTERWEAR", item_type: "JACKET", color: "black", new_outfits: 7 },
];

// The four cards, in display order.
const CARD_CATEGORIES = ["TOP", "BOTTOM", "SHOES", "OUTERWEAR"];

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

// "White sneakers". Falls back to the category word ("White top") when the
// backend doesn't send an item_type.
function suggestionName(suggestion, categoryLabel) {
  const what = suggestion.item_type ? typeLabel(suggestion.item_type) : categoryLabel;
  return `${capitalize(suggestion.color ?? "")} ${what.toLowerCase()}`.trim();
}

function SuggestionCard({ category, suggestion }) {
  const categoryLabel = CATEGORY_LABELS[category] ?? capitalize(String(category).toLowerCase());

  if (!suggestion) {
    return (
      <article className="buy-card buy-card-empty">
        <span className="buy-card-category">{categoryLabel}</span>
        <div className="buy-card-swatch" aria-hidden="true" />
        <div className="buy-card-body">
          <p className="buy-card-unlock">No {categoryLabel.toLowerCase()} suggestion yet.</p>
        </div>
      </article>
    );
  }

  const color = suggestion.color ?? "";
  const count = suggestion.new_outfits;

  return (
    <article className="buy-card">
      <span className="buy-card-category">{categoryLabel}</span>
      {/* The color names are plain CSS color words (black, navy, beige...);
          anything the browser doesn't know just shows the neutral fill. */}
      <div className="buy-card-swatch" style={color ? { backgroundColor: color } : undefined} aria-hidden="true" />
      <div className="buy-card-body">
        <p className="buy-card-title">{suggestionName(suggestion, categoryLabel)}</p>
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

    const request = USE_MOCK
      ? new Promise((resolve) => setTimeout(() => resolve({ data: { suggestions: MOCK_SUGGESTIONS } }), 600))
      : apiClient.get("/outfits/best_next_buy/");

    request
      .then((res) => {
        if (cancelled) return;
        const list = Array.isArray(res.data?.suggestions) ? res.data.suggestions : [];
        setSuggestions(list);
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
        The best piece to buy in each category to unlock the most new outfits with what's already in your closet.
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
          {CARD_CATEGORIES.map((cat) => (
            <SuggestionCard key={cat} category={cat} suggestion={suggestions.find((s) => s.category === cat)} />
          ))}
        </div>
      )}
    </div>
  );
}