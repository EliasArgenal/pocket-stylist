// TODO (Irineo): Outfit screen.
// Should call /api/outfits/suggest/ via apiClient and let the user
// browse/save a suggested outfit.

import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import apiClient from "../api/client";
import { LoadingState, ErrorState, EmptyState, DemoLoadButton } from "../PageStates.jsx";
import { loadErrorMessage, actionErrorMessage } from "../errors.js";
import { useToast } from "../ToastContext.jsx";
import { SocksControl, useSocksList } from "../SocksPicker.jsx";

const OCCASION_OPTIONS = [
  { value: "", label: "Any occasion" },
  { value: "CASUAL", label: "Casual" },
  { value: "FORMAL", label: "Formal" },
  { value: "ATHLETIC", label: "Athletic" },
];

// Max length of the optional "Why don't you like it?" note (backend field is a TextField).
const DISLIKE_REASON_MAX = 200;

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

function OutfitCard({ outfit, name, onNameChange, socksList, socks, onPickSocks, ratingState, onRate, onConfirmRemoval, onReasonChange, onSubmitRemoval, onDeclineRemoval }) {
  const saving = ratingState?.saving ?? false;
  const saved = ratingState?.saved ?? null;
  const locked = saving || saved !== null;

  const awaitingRemovalChoice = ratingState?.promptRemoval === true;
  const removing = ratingState?.removing ?? false;
  const removed = ratingState?.removed ?? false;
  const askingReason = ratingState?.askingReason === true;
  const reason = ratingState?.reason ?? "";

  // Removed outfits disappear from the page right away.
  if (removed) return null;

  return (
    <article className="outfit-card">
      <div className="outfit-items">
        {outfit.map((item) => (
          <OutfitItemTile key={item.id} item={item} />
        ))}
        {/* Optional extra card: pick socks for this outfit. */}
        <SocksControl socksList={socksList} value={socks} onPick={onPickSocks} disabled={saving} />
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

        {saved && !awaitingRemovalChoice && (
          <span className="outfit-feedback-note">
            Saved as "{ratingState.savedName || "Custom Outfit"}"
          </span>
        )}
        {ratingState?.error && (
          <span className="outfit-feedback-note outfit-feedback-note-error">{ratingState.error}</span>
        )}
      </div>

      {awaitingRemovalChoice && !askingReason && (
        <div className="outfit-removal-confirm" role="alertdialog" aria-label="Remove this outfit?">
          <p className="outfit-removal-text">Remove this outfit?</p>
          <div className="outfit-removal-actions">
            <button
              type="button"
              className="outfit-removal-btn outfit-removal-btn-confirm"
              onClick={onConfirmRemoval}
            >
              Yes, remove
            </button>
            <button type="button" className="outfit-removal-btn" onClick={onDeclineRemoval}>
              No, keep it
            </button>
          </div>
        </div>
      )}

      {awaitingRemovalChoice && askingReason && (
        <div className="outfit-removal-confirm" role="alertdialog" aria-label="Why don't you like it?">
          <label className="outfit-removal-text" htmlFor="dislike-reason">
            Why don't you like it? <span className="outfit-removal-optional">(optional)</span>
          </label>
          <textarea
            id="dislike-reason"
            className="outfit-reason-input"
            rows={3}
            maxLength={DISLIKE_REASON_MAX}
            placeholder="e.g. the colors clash"
            value={reason}
            disabled={removing}
            onChange={(e) => onReasonChange(e.target.value)}
          />
          <p className="outfit-reason-count">
            {reason.length}/{DISLIKE_REASON_MAX}
          </p>
          <div className="outfit-removal-actions">
            <button
              type="button"
              className="outfit-removal-btn outfit-removal-btn-confirm"
              disabled={removing}
              onClick={() => onSubmitRemoval(reason)}
            >
              {removing ? "Removing…" : "Remove"}
            </button>
            <button
              type="button"
              className="outfit-removal-btn"
              disabled={removing}
              onClick={() => onSubmitRemoval("")}
            >
              Skip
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
  const [socksPicks, setSocksPicks] = useState({}); // { [index]: sock item | null }
  const { showToast } = useToast();

  function resetRatings() {
    setRatings({});
    setNames({});
    setSocksPicks({});
  }

  // Picks socks for the outfit at `index`. Before the outfit is saved the
  // choice is just remembered (it goes out with the thumbs up/down POST);
  // once it exists, it's saved right away with PATCH. Returns true on success.
  async function handlePickSocks(index, sock) {
    const existingId = ratings[index]?.outfitId;
    if (existingId) {
      try {
        await apiClient.patch(`/outfits/${existingId}/`, { socks: sock ? sock.id : null });
        showToast(sock ? "Socks saved." : "Socks removed.", "success");
      } catch (err) {
        console.error("Failed to save socks:", err);
        showToast("Couldn't save socks.", "error");
        return false;
      }
    }
    setSocksPicks((prev) => ({ ...prev, [index]: sock }));
    return true;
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
        // Optional socks chosen on the card ("No socks" = leave it out).
        ...(socksPicks[index] ? { socks: socksPicks[index].id } : {}),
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

  // Step 1: "Yes, remove" -> swap the popup for the "Why don't you like it?" box.
  function handleConfirmRemoval(index) {
    setRatings((prev) => ({
      ...prev,
      [index]: { ...prev[index], askingReason: true, reason: "", removeError: null },
    }));
  }

  function handleReasonChange(index, value) {
    setRatings((prev) => ({ ...prev, [index]: { ...prev[index], reason: value } }));
  }

  // Step 2: Remove (with a reason) or Skip (reason ""). Both soft-remove the
  // outfit with PATCH. The card is hidden immediately; if the request
  // fails it comes back with an error so nothing is silently lost.
  async function handleSubmitRemoval(index, reason) {
    const current = ratings[index];
    if (!current?.outfitId) return;
    const dislikeReason = (reason || "").trim().slice(0, DISLIKE_REASON_MAX);

    setRatings((prev) => ({
      ...prev,
      [index]: { ...prev[index], removing: true, removeError: null, removed: true },
    }));

    try {
      await apiClient.patch(`/outfits/${current.outfitId}/`, {
        removed: true,
        dislike_reason: dislikeReason,
      });
      setRatings((prev) => ({
        ...prev,
        [index]: { ...prev[index], removing: false, promptRemoval: false, askingReason: false },
      }));
      showToast("Outfit removed.", "success", {
        actionLabel: "Undo",
        onAction: () => handleUndoRemoval(index, current.outfitId),
      });
    } catch (err) {
      console.error("Failed to remove outfit:", err);
      setRatings((prev) => ({
        ...prev,
        [index]: {
          ...prev[index],
          removing: false,
          removed: false,
          removeError: "Couldn't remove this outfit. Try again.",
        },
      }));
      showToast("Couldn't remove outfit.", "error");
    }
  }

  // Undo for ~8 seconds after a removal: PATCH removed:false and put the card
  // back (still rated thumbs down, without the removal prompt).
  async function handleUndoRemoval(index, outfitId) {
    try {
      await apiClient.patch(`/outfits/${outfitId}/`, { removed: false });
      // Only touch the card if it's still the same outfit at that position
      // (new suggestions may have replaced the list in the meantime).
      setRatings((prev) =>
        prev[index]?.outfitId === outfitId
          ? {
              ...prev,
              [index]: {
                ...prev[index],
                removed: false,
                promptRemoval: false,
                askingReason: false,
                reason: "",
                removeError: null,
              },
            }
          : prev
      );
      showToast("Outfit restored.", "success");
    } catch (err) {
      console.error("Failed to restore outfit:", err);
      showToast("Couldn't undo. Try again in a moment.", "error");
    }
  }

  function handleDeclineRemoval(index) {
    setRatings((prev) => ({ ...prev, [index]: { ...prev[index], promptRemoval: false } }));
  }

  return {
    ratings,
    names,
    setName,
    socksPicks,
    handlePickSocks,
    handleRate,
    handleConfirmRemoval,
    handleReasonChange,
    handleSubmitRemoval,
    handleDeclineRemoval,
    resetRatings,
  };
}

function OutfitResultList({ outfits, actions }) {
  const socksList = useSocksList(); // the user's socks, loaded once for all cards
  if (outfits.length === 0) return null;
  return (
    <div className="outfit-list">
      {outfits.map((outfit, index) => (
        <OutfitCard
          key={index}
          outfit={outfit}
          name={actions.names[index] ?? ""}
          onNameChange={(value) => actions.setName(index, value)}
          socksList={socksList}
          socks={actions.socksPicks[index] ?? null}
          onPickSocks={(sock) => actions.handlePickSocks(index, sock)}
          ratingState={actions.ratings[index]}
          onRate={(rating) => actions.handleRate(index, rating)}
          onConfirmRemoval={() => actions.handleConfirmRemoval(index)}
          onReasonChange={(value) => actions.handleReasonChange(index, value)}
          onSubmitRemoval={(reason) => actions.handleSubmitRemoval(index, reason)}
          onDeclineRemoval={() => actions.handleDeclineRemoval(index)}
        />
      ))}
    </div>
  );
}

// "‹ Prev 1 2 3 … 14 Next ›" -- shows a window of page numbers around the current one.
function Pagination({ page, pages, onChange }) {
  if (pages <= 1) return null;
  const numbers = [];
  for (let p = 1; p <= pages; p += 1) {
    if (p === 1 || p === pages || Math.abs(p - page) <= 1) numbers.push(p);
    else if (numbers[numbers.length - 1] !== "…") numbers.push("…");
  }
  return (
    <nav className="outfit-pagination" aria-label="Outfit pages">
      <button type="button" onClick={() => onChange(page - 1)} disabled={page <= 1}>
        ‹ Prev
      </button>
      {numbers.map((n, i) =>
        n === "…" ? (
          <span key={`gap-${i}`} className="outfit-pagination-gap">
            …
          </span>
        ) : (
          <button
            key={n}
            type="button"
            className={n === page ? "is-current" : ""}
            aria-current={n === page ? "page" : undefined}
            onClick={() => onChange(n)}
          >
            {n}
          </button>
        )
      )}
      <button type="button" onClick={() => onChange(page + 1)} disabled={page >= pages}>
        Next ›
      </button>
    </nav>
  );
}

// ---- Context-assisted tab (original suggester, unchanged) ----

function ContextPanel() {
  const [occasion, setOccasion] = useState(""); // "" = any
  const [factorWeather, setFactorWeather] = useState(false);
  // Optional trip planning (only used while "Factor in the weather" is on):
  // a future date and a place. Blank = today's weather at the default location.
  const [date, setDate] = useState("");
  const [locationInput, setLocationInput] = useState(""); // what's typed
  const [location, setLocation] = useState(""); // applied on Enter / blur / pick
  const [place, setPlace] = useState(null); // exact city picked from the list: { label, lat, lon }
  const [placeOptions, setPlaceOptions] = useState([]);
  const [placeOpen, setPlaceOpen] = useState(false);
  const [weatherInfo, setWeatherInfo] = useState(null); // { band, location, when, note }
  const [suggestions, setSuggestions] = useState([]);
  const [status, setStatus] = useState("loading"); // "loading" | "ready" | "error"
  const [loadError, setLoadError] = useState("");
  const [attempt, setAttempt] = useState(0); // bump to retry
  // Paging: `seed` fixes the shuffled order so page 2 continues page 1; a new
  // search (any filter change) starts over on page 1 with a fresh shuffle.
  const [page, setPage] = useState(1);
  const [seed, setSeed] = useState(() => Math.floor(Math.random() * 1e9));
  const [meta, setMeta] = useState({ total: 0, pages: 1, pageSize: 6 });

  const actions = useOutfitActions(suggestions);
  const today = new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD, local
  const maxDate = new Date(Date.now() + 15 * 86400000).toLocaleDateString("en-CA"); // forecasts reach ~16 days

  const filterKey = JSON.stringify([occasion, factorWeather, date, location, place?.label ?? ""]);
  const lastFilterKey = useRef(filterKey);

  useEffect(() => {
    if (lastFilterKey.current !== filterKey) {
      // Filters changed: back to page 1 with a new shuffle (this re-runs the effect).
      lastFilterKey.current = filterKey;
      setPage(1);
      setSeed(Math.floor(Math.random() * 1e9));
      return undefined;
    }

    let cancelled = false;
    setStatus("loading");
    actions.resetRatings(); // suggestion indices are about to change under them

    const params = { page, seed };
    if (occasion) params.occasion = occasion;
    if (factorWeather) {
      params.factor_weather = "true";
      if (date) params.date = date;
      if (place) {
        params.location = place.label;
        params.lat = place.lat;
        params.lon = place.lon;
      } else if (location.trim()) {
        params.location = location.trim();
      }
    }

    apiClient
      .get("/outfits/suggest/", { params })
      .then((res) => {
        if (cancelled) return;
        // Response shape: { outfits, weather }. (Also accepts a bare array.)
        const outfits = Array.isArray(res.data) ? res.data : res.data?.outfits;
        setSuggestions(Array.isArray(outfits) ? outfits : []);
        setWeatherInfo(Array.isArray(res.data) ? null : res.data?.weather ?? null);
        if (!Array.isArray(res.data)) {
          setMeta({
            total: res.data?.total ?? (Array.isArray(outfits) ? outfits.length : 0),
            pages: res.data?.pages ?? 1,
            pageSize: res.data?.page_size ?? 6,
          });
        }
        setStatus("ready");
      })
      .catch((err) => {
        console.error("Failed to load outfit suggestions:", err);
        if (cancelled) return;
        setLoadError(loadErrorMessage(err, "outfit suggestions"));
        setStatus("error");
      });

    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filterKey, page, seed, attempt]);

  function goToPage(p) {
    setPage(p);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  // City autocomplete: after a short pause in typing, ask the backend for
  // matching cities (needs 3+ characters).
  useEffect(() => {
    const q = locationInput.trim();
    if (place || q.length < 3) {
      setPlaceOptions([]);
      return undefined;
    }
    let cancelled = false;
    const timer = setTimeout(() => {
      apiClient
        .get("/outfits/places/", { params: { q } })
        .then((res) => {
          if (!cancelled) setPlaceOptions(Array.isArray(res.data) ? res.data : []);
        })
        .catch(() => {
          if (!cancelled) setPlaceOptions([]);
        });
    }, 300);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [locationInput, place]);

  function pickPlace(p) {
    setPlace(p);
    setLocationInput(p.label);
    setLocation(p.label);
    setPlaceOpen(false);
  }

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
          {factorWeather && (date || location) ? "Factor in the weather" : "Factor in today's weather"}
        </label>
      </div>

      {factorWeather && (
        <div className="outfit-controls">
          <div className="outfit-field">
            <label htmlFor="outfit-date">Date (optional)</label>
            <input
              id="outfit-date"
              type="date"
              value={date}
              min={today}
              max={maxDate}
              onChange={(e) => setDate(e.target.value)}
            />
          </div>
          <div className="outfit-field outfit-place">
            <label htmlFor="outfit-location">Location (optional)</label>
            <input
              id="outfit-location"
              type="text"
              autoComplete="off"
              placeholder="e.g. New York"
              value={locationInput}
              onChange={(e) => {
                setLocationInput(e.target.value);
                setPlace(null); // typing again drops the previous pick
                setPlaceOpen(true);
                if (!e.target.value.trim()) setLocation("");
              }}
              onFocus={() => setPlaceOpen(true)}
              onBlur={() => {
                setPlaceOpen(false);
                if (!place) setLocation(locationInput);
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  setPlaceOpen(false);
                  if (!place) setLocation(locationInput);
                }
                if (e.key === "Escape") setPlaceOpen(false);
              }}
            />
            {placeOpen && placeOptions.length > 0 && (
              <ul className="outfit-place-list" role="listbox">
                {placeOptions.map((p) => (
                  <li
                    key={`${p.label}-${p.lat}`}
                    role="option"
                    onMouseDown={(e) => {
                      e.preventDefault(); // keep the input from blurring first
                      pickPlace(p);
                    }}
                  >
                    {p.label}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}

      {factorWeather && weatherInfo && (weatherInfo.note || weatherInfo.band) && (
        <p className="outfit-manual-hint">
          {weatherInfo.note ||
            `Weather: ${weatherInfo.band.toLowerCase()}${weatherInfo.location ? ` in ${weatherInfo.location}` : ""}${
              weatherInfo.when ? ` on ${weatherInfo.when.slice(0, 10)}` : ""
            }`}
        </p>
      )}

      {status === "loading" && <LoadingState message="Finding outfits…" />}

      {status === "error" && <ErrorState message={loadError} onRetry={() => setAttempt((n) => n + 1)} />}

      {status === "ready" && suggestions.length === 0 && (
        <EmptyState stacked
          title="No outfit suggestions yet"
          text="Either your closet is missing a top, bottom, or pair of shoes, none of your current pieces are a confident color match yet, or nothing fits the occasion/weather filters above — try loosening them."
        >
          <Link to="/upload" className="closet-empty-cta">
            Upload an item
          </Link>
          <DemoLoadButton onLoaded={() => setAttempt((n) => n + 1)} />
        </EmptyState>
      )}

      {status === "ready" && meta.total > 0 && (
        <p className="outfit-count">
          Showing {(page - 1) * meta.pageSize + 1}–{(page - 1) * meta.pageSize + suggestions.length} of{" "}
          {meta.total} outfits
        </p>
      )}

      <OutfitResultList outfits={suggestions} actions={actions} />

      <Pagination page={page} pages={meta.pages} onChange={goToPage} />
    </div>
  );
}

// ---- Manual tab ----

function ManualPanel() {
  const [items, setItems] = useState([]);
  const [status, setStatus] = useState("loading"); // "loading" | "ready" | "error"
  const [loadError, setLoadError] = useState("");
  const [attempt, setAttempt] = useState(0); // bump to retry
  const [selectedIds, setSelectedIds] = useState([]);

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");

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
        if (cancelled) return;
        setLoadError(loadErrorMessage(err, "your closet"));
        setStatus("error");
      });

    return () => {
      cancelled = true;
    };
  }, [attempt]);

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
      {status === "loading" && <LoadingState message="Loading your closet…" />}

      {status === "error" && <ErrorState message={loadError} onRetry={() => setAttempt((n) => n + 1)} />}

      {status === "ready" && items.length === 0 && (
        <EmptyState stacked
          title="Your closet is empty"
          text="Upload a few pieces first, then come back to build an outfit manually."
        >
          <Link to="/upload" className="closet-empty-cta">
            Upload an item
          </Link>
          <DemoLoadButton onLoaded={() => setAttempt((n) => n + 1)} />
        </EmptyState>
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
        location: res.data?.location ?? null,
        weatherNote: res.data?.weather_note ?? null,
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
        setErrorMessage(actionErrorMessage(err, "getting suggestions for that"));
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

      {status === "loading" && <LoadingState message="Thinking about what to suggest…" />}

      {status === "error" && (
        <ErrorState message={errorMessage} onRetry={() => handleSubmit({ preventDefault() {} })} />
      )}

      {status === "ready" && parsed && (parsed.occasion || parsed.datetime || parsed.weatherBand || parsed.location) && (
        <p className="outfit-manual-hint">
          Read as: {[parsed.occasion, parsed.location, parsed.datetime, parsed.weatherBand].filter(Boolean).join(" · ")}
        </p>
      )}

      {status === "ready" && parsed?.weatherNote && <p className="outfit-manual-hint">{parsed.weatherNote}</p>}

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
