// TODO (Irineo): Outfit screen.
// Should call /api/outfits/suggest/ via apiClient and let the user
// browse/save a suggested outfit.

import { useEffect, useMemo, useState } from "react";
import apiClient from "../api/client";
import { useToast } from "../ToastContext.jsx";

const OCCASION_OPTIONS = [
  { value: "", label: "Any occasion" },
  { value: "CASUAL", label: "Casual" },
  { value: "FORMAL", label: "Formal" },
  { value: "ATHLETIC", label: "Athletic" },
];

const MODES = [
  { value: "context", label: "Context-assisted" },
  { value: "manual", label: "Manual" },
  { value: "chat", label: "Chat" },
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
        {removed && <span className="outfit-feedback-note">Removed</span>}
        {ratingState?.error && (
          <span className="outfit-feedback-note outfit-feedback-note-error">{ratingState.error}</span>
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
            <button type="button" className="outfit-removal-btn" disabled={removing} onClick={onDeclineRemoval}>
              No, keep it
            </button>
          </div>
          {ratingState?.removeError && (
            <p className="outfit-feedback-note outfit-feedback-note-error">{ratingState.removeError}</p>
          )}
        </div>
      )}
    </article>
  );
}

// Shared save/rate/remove logic for a list of candidate outfits (each a
// plain array of closet-item objects). `outfits` is read fresh on every
// call, so each panel below just re-creates this hook with whatever
// outfits it currently has -- a new suggest/search/selection naturally
// clears old ratings (see panels' own effects).
function useOutfitActions(outfits) {
  const [ratings, setRatings] = useState({}); // { [index]: {...} }
  const [names, setNames] = useState({}); // { [index]: string }
  const { showToast } = useToast();

  function resetRatings() {
    setRatings({});
    setNames({});
  }

  function setName(index, value) {
    setNames((prev) => ({ ...prev, [index]: value }));
  }

  async function handleRate(index, rating) {
    const outfit = outfits[index];
    if (!outfit) return;
    const name = (names[index] ?? "").trim();

    setRatings((prev) => ({
      ...prev,
      [index]: { saving: true, saved: null, savedName: null, error: null },
    }));

    try {
      const res = await apiClient.post("/outfits/", {
        items: outfit.map((item) => item.id),
        rating,
        // Blank means unnamed on the model -- "Custom Outfit" is a
        // display-time fallback, not something we send.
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
      // "rating" and "outfit-creation" are the same call here (saving a
      // rated outfit is what creates it), so one toast covers both.
      showToast(
        rating === "UP" ? "Outfit saved — thumbs up!" : "Outfit saved — thumbs down noted.",
        "success"
      );
    } catch (err) {
      console.error("Failed to save outfit rating:", err);
      setRatings((prev) => ({
        ...prev,
        [index]: { saving: false, saved: null, savedName: null, error: "Couldn't save your feedback." },
      }));
      showToast("Couldn't save your feedback.", "error");
    }
  }

  async function handleConfirmRemoval(index) {
    const current = ratings[index];
    if (!current?.outfitId) return;

    setRatings((prev) => ({ ...prev, [index]: { ...prev[index], removing: true, removeError: null } }));

    try {
      await apiClient.delete(`/outfits/${current.outfitId}/`);
      setRatings((prev) => ({
        ...prev,
        [index]: { ...prev[index], removing: false, promptRemoval: false, removed: true },
      }));
      showToast("Outfit removed.", "success");
    } catch (err) {
      console.error("Failed to remove outfit:", err);
      setRatings((prev) => ({
        ...prev,
        [index]: { ...prev[index], removing: false, removeError: "Couldn't remove this outfit." },
      }));
      showToast("Couldn't remove outfit.", "error");
    }
  }

  function handleDeclineRemoval(index) {
    setRatings((prev) => ({ ...prev, [index]: { ...prev[index], promptRemoval: false } }));
  }

  return { ratings, names, setName, handleRate, handleConfirmRemoval, handleDeclineRemoval, resetRatings };
}

function OutfitResultList({ outfits, actions }) {
  if (outfits.length === 0) return null;
  return (
    <div className="outfit-list">
      {outfits.map((outfit, index) => (
        <OutfitCard
          key={index}
          outfit={outfit}
          name={actions.names[index] ?? ""}
          onNameChange={(value) => actions.setName(index, value)}
          ratingState={actions.ratings[index]}
          onRate={(rating) => actions.handleRate(index, rating)}
          onConfirmRemoval={() => actions.handleConfirmRemoval(index)}
          onDeclineRemoval={() => actions.handleDeclineRemoval(index)}
        />
      ))}
    </div>
  );
}

// ---- Context-assisted tab (original suggester, unchanged) ----

function ContextPanel() {
  const [occasion, setOccasion] = useState(""); // "" = any
  const [factorWeather, setFactorWeather] = useState(false);
  const [suggestions, setSuggestions] = useState([]);
  const [status, setStatus] = useState("loading"); // "loading" | "ready" | "error"

  const actions = useOutfitActions(suggestions);

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");
    actions.resetRatings(); // suggestion indices are about to change under them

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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [occasion, factorWeather]);

  return (
    <div>
      <div className="outfit-controls">
        <div className="outfit-field">
          <label htmlFor="outfit-occasion">Occasion</label>
          <select id="outfit-occasion" value={occasion} onChange={(e) => setOccasion(e.target.value)}>
            {OCCASION_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <label className="outfit-toggle">
          <input type="checkbox" checked={factorWeather} onChange={(e) => setFactorWeather(e.target.checked)} />
          <span className="outfit-toggle-track" aria-hidden="true" />
          Factor in today's weather
        </label>
      </div>

      {status === "loading" && <p className="closet-status">Finding outfits…</p>}

      {status === "error" && (
        <p className="closet-status closet-status-error">
          Couldn't load suggestions. Make sure the backend is running and VITE_API_TOKEN is set (see
          src/api/client.js).
        </p>
      )}

      {status === "ready" && suggestions.length === 0 && (
        <div className="closet-empty">
          <p className="closet-empty-title">No outfit suggestions yet</p>
          <p className="closet-empty-text">
            Either your closet is missing a top, bottom, or pair of shoes, none of your current pieces are a
            confident color match yet, or nothing fits the occasion/weather filters above — try loosening them.
          </p>
        </div>
      )}

      <OutfitResultList outfits={suggestions} actions={actions} />
    </div>
  );
}

// ---- Manual tab ----

function ManualPanel() {
  const [items, setItems] = useState([]);
  const [status, setStatus] = useState("loading"); // "loading" | "ready" | "error"
  const [selectedIds, setSelectedIds] = useState([]);

  useEffect(() => {
    let cancelled = false;

    apiClient
      .get("/closet/items/")
      .then((res) => {
        if (cancelled) return;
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

  function toggleSelected(id) {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  // Build the outfit in closet order, not selection order, so it reads
  // the same way the grid above it does.
  const selectedItems = useMemo(
    () => items.filter((item) => selectedIds.includes(item.id)),
    [items, selectedIds]
  );
  // A single candidate outfit once at least one piece is picked -- same
  // "array of outfits" shape useOutfitActions expects from the other
  // two tabs, just always length 0 or 1 here.
  const outfits = selectedItems.length > 0 ? [selectedItems] : [];

  const actions = useOutfitActions(outfits);

  // A rated-and-removed manual outfit shouldn't still show as "selected"
  // on the grid, and a fresh selection should start the save state over.
  useEffect(() => {
    actions.resetRatings();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedIds.join(",")]);

  return (
    <div>
      {status === "loading" && <p className="closet-status">Loading your closet…</p>}

      {status === "error" && (
        <p className="closet-status closet-status-error">
          Couldn't load your closet. Make sure the backend is running and VITE_API_TOKEN is set (see
          src/api/client.js).
        </p>
      )}

      {status === "ready" && items.length === 0 && (
        <div className="closet-empty">
          <p className="closet-empty-title">Your closet is empty</p>
          <p className="closet-empty-text">Upload a few pieces first, then come back to build an outfit manually.</p>
        </div>
      )}

      {status === "ready" && items.length > 0 && (
        <>
          <p className="outfit-manual-hint">Tap pieces to add them to your outfit.</p>
          <div className="closet-grid">
            {items.map((item) => {
              const selected = selectedIds.includes(item.id);
              const imageUrl = item.processed_image_url || item.image_url;
              const title = [item.color && capitalize(item.color), item.category_display]
                .filter(Boolean)
                .join(" ");
              return (
                <button
                  type="button"
                  key={item.id}
                  className={`closet-card closet-card-selectable${selected ? " closet-card-selected" : ""}`}
                  onClick={() => toggleSelected(item.id)}
                  aria-pressed={selected}
                >
                  <div className="closet-card-swatch">
                    {imageUrl ? (
                      <img src={imageUrl} alt={title || "Clothing item"} className="closet-card-image" />
                    ) : (
                      <span className="closet-card-image-fallback">No image</span>
                    )}
                  </div>
                  <div className="closet-card-body">
                    <p className="closet-card-name">{title || "Untitled item"}</p>
                  </div>
                </button>
              );
            })}
          </div>

          {outfits.length === 0 && (
            <p className="outfit-manual-hint">Pick at least one piece to preview and save your outfit.</p>
          )}

          <OutfitResultList outfits={outfits} actions={actions} />
        </>
      )}
    </div>
  );
}

// ---- Chat tab ----

function ChatPanel() {
  const [text, setText] = useState("");
  const [suggestions, setSuggestions] = useState([]);
  // Echo of what the backend's LLM parsed out of the message (occasion,
  // datetime, weather_band) -- shown back to the user so they can tell
  // at a glance whether their phrasing landed right, e.g. "Read as:
  // FORMAL, tomorrow 7:00 PM, COLD".
  const [parsed, setParsed] = useState(null);
  // "idle" | "loading" | "ready" | "error" | "unavailable"
  const [status, setStatus] = useState("idle");
  const [errorMessage, setErrorMessage] = useState("");

  const actions = useOutfitActions(suggestions);

  async function handleSubmit(e) {
    e.preventDefault();
    const query = text.trim();
    if (!query) return;

    setStatus("loading");
    actions.resetRatings();

    try {
      // Response shape: { occasion, datetime, weather_band, outfits }.
      // (Not a bare array like /suggest/ -- confirmed against the
      // actual suggest_from_text view, not guessed.)
      const res = await apiClient.post("/outfits/suggest_from_text/", { message: query });
      setSuggestions(Array.isArray(res.data?.outfits) ? res.data.outfits : []);
      setParsed({
        occasion: res.data?.occasion ?? null,
        datetime: res.data?.datetime ?? null,
        weatherBand: res.data?.weather_band ?? null,
      });
      setStatus("ready");
    } catch (err) {
      setParsed(null);
      if (err.response?.status === 404) {
        // Endpoint not deployed yet -- not a real failure.
        console.warn("suggest_from_text isn't available yet:", err);
        setStatus("unavailable");
      } else if (err.response?.status === 400 || err.response?.status === 503) {
        // Bad/too-long message, or the LLM parse itself failed -- the
        // backend already sends a specific, user-readable reason in
        // `detail` for both of these, so show that instead of generic
        // copy.
        console.error("suggest_from_text rejected the request:", err);
        setErrorMessage(err.response.data?.detail || "Couldn't understand that request.");
        setStatus("error");
      } else {
        console.error("Failed to get outfit suggestions from text:", err);
        setErrorMessage("Couldn't get suggestions for that. Make sure the backend is running and VITE_API_TOKEN is set (see src/api/client.js).");
        setStatus("error");
      }
    }
  }

  return (
    <div>
      <form className="outfit-chat-form" onSubmit={handleSubmit}>
        <label htmlFor="outfit-chat-input" className="outfit-chat-label">
          Describe what you need an outfit for
        </label>
        <div className="outfit-chat-row">
          <input
            id="outfit-chat-input"
            type="text"
            placeholder='e.g. "dinner with my in-laws tomorrow at 7pm"'
            value={text}
            onChange={(e) => setText(e.target.value)}
            disabled={status === "loading"}
            maxLength={500}
          />
          <button type="submit" disabled={status === "loading" || !text.trim()}>
            {status === "loading" ? "Thinking…" : "Get outfits"}
          </button>
        </div>
      </form>

      {status === "unavailable" && (
        <p className="closet-status closet-status-error">
          Chat-based suggestions aren't live yet — this is waiting on the backend endpoint. Try the
          Context-assisted or Manual tabs for now.
        </p>
      )}

      {status === "error" && <p className="closet-status closet-status-error">{errorMessage}</p>}

      {status === "ready" && parsed && (parsed.occasion || parsed.datetime || parsed.weatherBand) && (
        <p className="outfit-manual-hint">
          Read as: {[parsed.occasion, parsed.datetime, parsed.weatherBand].filter(Boolean).join(" · ")}
        </p>
      )}

      {status === "ready" && suggestions.length === 0 && (
        <div className="closet-empty">
          <p className="closet-empty-title">No outfits came back for that</p>
          <p className="closet-empty-text">Try rephrasing, or be a bit more specific about the occasion.</p>
        </div>
      )}

      <OutfitResultList outfits={suggestions} actions={actions} />
    </div>
  );
}

export default function Outfit() {
  const [mode, setMode] = useState("context");

  const subtitleByMode = {
    context: "Picked automatically for color harmony — not just every possible combo.",
    manual: "Build your own outfit by picking pieces straight from your closet.",
    chat: "Tell us what it's for, in your own words, and we'll suggest a few outfits.",
  };

  return (
    <div>
      <div className="outfit-header">
        <h1>Create Outfit</h1>
        <p className="outfit-subtitle">{subtitleByMode[mode]}</p>
      </div>

      <div className="outfit-mode-tabs" role="tablist" aria-label="Create outfit mode">
        {MODES.map((m) => (
          <button
            key={m.value}
            type="button"
            role="tab"
            aria-selected={mode === m.value}
            className={`outfit-mode-tab${mode === m.value ? " outfit-mode-tab-active" : ""}`}
            onClick={() => setMode(m.value)}
          >
            {m.label}
          </button>
        ))}
      </div>

      {mode === "context" && <ContextPanel />}
      {mode === "manual" && <ManualPanel />}
      {mode === "chat" && <ChatPanel />}
    </div>
  );
}
