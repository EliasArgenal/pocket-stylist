// TODO (Irineo): Outfit screen.
// Should call /api/outfits/suggest/ via apiClient and let the user
// browse/save a suggested outfit.

import { useEffect, useState } from "react";
import apiClient from "../api/client";

const OCCASION_OPTIONS = [
  { value: "", label: "Any occasion" },
  { value: "CASUAL", label: "Casual" },
  { value: "FORMAL", label: "Formal" },
  { value: "ATHLETIC", label: "Athletic" },
];

function capitalize(str) {
  if (!str) return "";
  return str.charAt(0).toUpperCase() + str.slice(1);
}

function OutfitItemTile({ item }) {
  const imageUrl = item.processed_image_url || item.image_url;
  const label = [item.color && capitalize(item.color), item.category_display]
    .filter(Boolean)
    .join(" ");

  return (
    <div className="outfit-item">
      <div className="outfit-item-swatch">
        {imageUrl ? (
          <img src={imageUrl} alt={label || "Clothing item"} className="closet-card-image" />
        ) : (
          <span className="closet-card-image-fallback">No image</span>
        )}
      </div>
      <p className="outfit-item-label">{label || "Item"}</p>
    </div>
  );
}

function OutfitCard({ outfit, name, onNameChange, ratingState, onRate, onConfirmRemoval, onDeclineRemoval }) {
  const saving = ratingState?.saving ?? false;
  const saved = ratingState?.saved ?? null;
  const locked = saving || saved !== null;

  const awaitingRemovalChoice = ratingState?.promptRemoval === true;
  const removing = ratingState?.removing ?? false;
  const removed = ratingState?.removed ?? false;

  return (
    <article className="outfit-card">
      <div className="outfit-items">
        {outfit.map((item) => (
          <OutfitItemTile key={item.id} item={item} />
        ))}
      </div>

      <div className="outfit-name-field">
        <input
          type="text"
          aria-label="Name this outfit"
          placeholder="Custom Outfit"
          value={name}
          onChange={(e) => onNameChange(e.target.value)}
          disabled={locked}
        />
      </div>

      <div className="outfit-card-footer">
        <button
          type="button"
          className={`outfit-feedback-btn${saved === "UP" ? " outfit-feedback-btn-active" : ""}`}
          disabled={locked}
          onClick={() => onRate("UP")}
          aria-label="Thumbs up"
        >
          👍
        </button>
        <button
          type="button"
          className={`outfit-feedback-btn${saved === "DOWN" ? " outfit-feedback-btn-active" : ""}`}
          disabled={locked}
          onClick={() => onRate("DOWN")}
          aria-label="Thumbs down"
        >
          👎
        </button>

        {saved && !awaitingRemovalChoice && !removed && (
          <span className="outfit-feedback-note">
            Saved as "{ratingState.savedName || "Custom Outfit"}"
          </span>
        )}
        {removed && (
          <span className="outfit-feedback-note">Removed</span>
        )}
        {ratingState?.error && (
          <span className="outfit-feedback-note outfit-feedback-note-error">
            {ratingState.error}
          </span>
        )}
      </div>

      {awaitingRemovalChoice && (
        <div className="outfit-removal-confirm" role="alertdialog" aria-label="Remove this outfit?">
          <p className="outfit-removal-text">Remove this outfit?</p>
          <div className="outfit-removal-actions">
            <button
              type="button"
              className="outfit-removal-btn outfit-removal-btn-confirm"
              disabled={removing}
              onClick={onConfirmRemoval}
            >
              {removing ? "Removing…" : "Yes, remove"}
            </button>
            <button
              type="button"
              className="outfit-removal-btn"
              disabled={removing}
              onClick={onDeclineRemoval}
            >
              No, keep it
            </button>
          </div>
          {ratingState?.removeError && (
            <p className="outfit-feedback-note outfit-feedback-note-error">
              {ratingState.removeError}
            </p>
          )}
        </div>
      )}
    </article>
  );
}

export default function Outfit() {
  const [occasion, setOccasion] = useState(""); // "" = any
  const [factorWeather, setFactorWeather] = useState(false);

  const [suggestions, setSuggestions] = useState([]);
  const [status, setStatus] = useState("loading"); // "loading" | "ready" | "error"
  const [ratings, setRatings] = useState({}); // { [index]: { saving, saved, savedName, error } }
  const [names, setNames] = useState({}); // { [index]: string } — user-typed outfit name

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");
    setRatings({}); // suggestion indices are about to change under them
    setNames({});

    const params = {};
    if (occasion) params.occasion = occasion;
    if (factorWeather) params.factor_weather = "true";

    apiClient
      .get("/outfits/suggest/", { params })
      .then((res) => {
        if (cancelled) return;
        setSuggestions(Array.isArray(res.data) ? res.data : []);
        setStatus("ready");
      })
      .catch((err) => {
        console.error("Failed to load outfit suggestions:", err);
        if (!cancelled) setStatus("error");
      });

    return () => {
      cancelled = true;
    };
  }, [occasion, factorWeather]);

  async function handleRate(index, rating) {
    const outfit = suggestions[index];
    const name = (names[index] ?? "").trim();

    setRatings((prev) => ({
      ...prev,
      [index]: { saving: true, saved: null, savedName: null, error: null },
    }));

    try {
      const res = await apiClient.post("/outfits/", {
        items: outfit.map((item) => item.id),
        rating,
        // Blank means unnamed on the model — the "Custom Outfit"
        // fallback is a display-time label, not something we send.
        ...(name ? { name } : {}),
      });
      setRatings((prev) => ({
        ...prev,
        [index]: {
          saving: false,
          saved: rating,
          savedName: name,
          error: null,
          outfitId: res.data.id,
          promptRemoval: res.data.prompt_removal === true,
        },
      }));
    } catch (err) {
      console.error("Failed to save outfit rating:", err);
      setRatings((prev) => ({
        ...prev,
        [index]: { saving: false, saved: null, savedName: null, error: "Couldn't save your feedback." },
      }));
    }
  }

  async function handleConfirmRemoval(index) {
    const current = ratings[index];
    if (!current?.outfitId) return;

    setRatings((prev) => ({
      ...prev,
      [index]: { ...prev[index], removing: true, removeError: null },
    }));

    try {
      await apiClient.delete(`/outfits/${current.outfitId}/`);
      setRatings((prev) => ({
        ...prev,
        [index]: { ...prev[index], removing: false, promptRemoval: false, removed: true },
      }));
    } catch (err) {
      console.error("Failed to remove outfit:", err);
      setRatings((prev) => ({
        ...prev,
        [index]: { ...prev[index], removing: false, removeError: "Couldn't remove this outfit." },
      }));
    }
  }

  function handleDeclineRemoval(index) {
    setRatings((prev) => ({
      ...prev,
      [index]: { ...prev[index], promptRemoval: false },
    }));
  }

  return (
    <div>
      <div className="outfit-header">
        <h1>Create Outfit</h1>
        <p className="outfit-subtitle">
          Picked automatically for color harmony — not just every possible
          combo.
        </p>
      </div>

      <div className="outfit-controls">
        <div className="outfit-field">
          <label htmlFor="outfit-occasion">Occasion</label>
          <select
            id="outfit-occasion"
            value={occasion}
            onChange={(e) => setOccasion(e.target.value)}
          >
            {OCCASION_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <label className="outfit-toggle">
          <input
            type="checkbox"
            checked={factorWeather}
            onChange={(e) => setFactorWeather(e.target.checked)}
          />
          <span className="outfit-toggle-track" aria-hidden="true" />
          Factor in today's weather
        </label>
      </div>

      {status === "loading" && <p className="closet-status">Finding outfits…</p>}

      {status === "error" && (
        <p className="closet-status closet-status-error">
          Couldn't load suggestions. Make sure the backend is running and
          VITE_API_TOKEN is set (see src/api/client.js).
        </p>
      )}

      {status === "ready" && suggestions.length === 0 && (
        <div className="closet-empty">
          <p className="closet-empty-title">No outfit suggestions yet</p>
          <p className="closet-empty-text">
            Either your closet is missing a top, bottom, or pair of shoes,
            none of your current pieces are a confident color match yet, or
            nothing fits the occasion/weather filters above — try loosening
            them.
          </p>
        </div>
      )}

      {status === "ready" && suggestions.length > 0 && (
        <div className="outfit-list">
          {suggestions.map((outfit, index) => (
            <OutfitCard
              key={index}
              outfit={outfit}
              name={names[index] ?? ""}
              onNameChange={(value) =>
                setNames((prev) => ({ ...prev, [index]: value }))
              }
              ratingState={ratings[index]}
              onRate={(rating) => handleRate(index, rating)}
              onConfirmRemoval={() => handleConfirmRemoval(index)}
              onDeclineRemoval={() => handleDeclineRemoval(index)}
            />
          ))}
        </div>
      )}
    </div>
  );
}
