// Saved Outfits screen.
//
// Lists every outfit the user has thumbs-up'd, via
// GET /api/outfits/?rating=UP. DRF paginates this (20/page), so the
// response is { results: [...], next, previous, count } rather than a
// bare array -- results start in state and more pages are appended as
// the user clicks "Load more" (next page's full URL comes straight from
// res.data.next, so it's just passed back into apiClient.get()).

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import apiClient from "../api/client";
import { LoadingState, ErrorState, EmptyState, DemoLoadButton } from "../PageStates.jsx";
import { loadErrorMessage } from "../errors.js";
import { useToast } from "../ToastContext.jsx";
import { SocksControl, useSocksList } from "../SocksPicker.jsx";

function capitalize(str) {
  if (!str) return "";
  return str.charAt(0).toUpperCase() + str.slice(1);
}

function SavedOutfitItemTile({ item }) {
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

// Today as YYYY-MM-DD in the user's LOCAL time (toISOString would use UTC and
// can be a day ahead in the evening).
function todayLocal() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

// "2026-11-10" -> "Nov 10". Built from the parts so there's no timezone shift.
function formatDay(isoDate) {
  const [y, m, d] = isoDate.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

function SavedOutfitCard({ outfit, socksList, onPickSocks, onUnsave, onWore, removing, removeError }) {
  const displayName = outfit.name?.trim() ? outfit.name : "Custom Outfit";

  // "Wore this?" date picker (per card).
  const [pickerOpen, setPickerOpen] = useState(false);
  const [wearDate, setWearDate] = useState("");
  const [logging, setLogging] = useState(false);
  const [wearError, setWearError] = useState("");
  const today = todayLocal();

  function openPicker() {
    setWearDate(today); // always defaults to today
    setWearError("");
    setPickerOpen(true);
  }

  async function confirmWore() {
    if (!wearDate) {
      setWearError("Pick a date.");
      return;
    }
    if (wearDate > today) {
      setWearError("You can't log a future date.");
      return;
    }
    setLogging(true);
    setWearError("");
    const error = await onWore(wearDate);
    setLogging(false);
    if (error) setWearError(error);
    else setPickerOpen(false);
  }

  return (
    <article className="outfit-card">
      <div className="outfit-items">
        {outfit.item_details.map((item) => (
          <SavedOutfitItemTile key={item.id} item={item} />
        ))}
        {/* Optional extra card: shows the chosen socks, or lets you pick some. */}
        <SocksControl
          socksList={socksList}
          value={outfit.socks_details ?? null}
          onPick={onPickSocks}
          disabled={removing}
        />
      </div>

      <div className="outfit-name-field">
        <input type="text" value={displayName} disabled />
      </div>

      <div className="outfit-card-footer">
        <button
          type="button"
          className="outfit-removal-btn outfit-removal-btn-confirm"
          disabled={removing}
          onClick={onUnsave}
        >
          {removing ? "Removing…" : "Unsave"}
        </button>
        <button
          type="button"
          className="outfit-removal-btn"
          disabled={removing || logging}
          onClick={pickerOpen ? () => setPickerOpen(false) : openPicker}
          aria-expanded={pickerOpen}
        >
          Wore this?
        </button>
        {removeError && (
          <span className="outfit-feedback-note outfit-feedback-note-error">{removeError}</span>
        )}
      </div>

      {pickerOpen && (
        <div className="wore-picker" role="group" aria-label="Log when you wore this outfit">
          <label className="wore-picker-label" htmlFor={`wore-date-${outfit.id}`}>
            When did you wear it?
          </label>
          <div className="wore-picker-row">
            <input
              id={`wore-date-${outfit.id}`}
              type="date"
              value={wearDate}
              max={today}
              onChange={(e) => setWearDate(e.target.value)}
              disabled={logging}
            />
            <button
              type="button"
              className="outfit-removal-btn outfit-removal-btn-confirm"
              disabled={logging}
              onClick={confirmWore}
            >
              {logging ? "Logging…" : "Confirm"}
            </button>
            <button
              type="button"
              className="outfit-removal-btn"
              disabled={logging}
              onClick={() => setPickerOpen(false)}
            >
              Cancel
            </button>
          </div>
          {wearError && <p className="outfit-feedback-note outfit-feedback-note-error">{wearError}</p>}
        </div>
      )}
    </article>
  );
}

export default function SavedOutfits() {
  const socksList = useSocksList();
  const [outfits, setOutfits] = useState([]);
  const [status, setStatus] = useState("loading"); // "loading" | "ready" | "error"
  const [loadError, setLoadError] = useState("");
  const [attempt, setAttempt] = useState(0); // bump to retry
  const [nextUrl, setNextUrl] = useState(null);
  const [loadingMore, setLoadingMore] = useState(false);
  // { [outfitId]: { removing, removeError } }
  const [rowState, setRowState] = useState({});

  const { showToast } = useToast();

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");

    apiClient
      .get("/outfits/", { params: { rating: "UP" } })
      .then((res) => {
        if (cancelled) return;
        setOutfits(Array.isArray(res.data?.results) ? res.data.results : []);
        setNextUrl(res.data?.next ?? null);
        setStatus("ready");
      })
      .catch((err) => {
        console.error("Failed to load saved outfits:", err);
        if (cancelled) return;
        setLoadError(loadErrorMessage(err, "your saved outfits"));
        setStatus("error");
      });

    return () => {
      cancelled = true;
    };
  }, [attempt]);

  async function handleLoadMore() {
    if (!nextUrl) return;
    setLoadingMore(true);
    try {
      // res.data.next is already a full URL, so this bypasses apiClient's
      // baseURL as normal for axios -- no manual URL-building needed.
      const res = await apiClient.get(nextUrl);
      setOutfits((prev) => [...prev, ...(Array.isArray(res.data?.results) ? res.data.results : [])]);
      setNextUrl(res.data?.next ?? null);
    } catch (err) {
      console.error("Failed to load more saved outfits:", err);
      showToast("Couldn't load more outfits. Try again.", "error");
    } finally {
      setLoadingMore(false);
    }
  }

  async function handleUnsave(outfitId) {
    setRowState((prev) => ({ ...prev, [outfitId]: { removing: true, removeError: null } }));
    try {
      await apiClient.delete(`/outfits/${outfitId}/`);
      setOutfits((prev) => prev.filter((o) => o.id !== outfitId));
      setRowState((prev) => {
        const next = { ...prev };
        delete next[outfitId];
        return next;
      });
      showToast("Outfit unsaved.", "success");
    } catch (err) {
      console.error("Failed to unsave outfit:", err);
      setRowState((prev) => ({
        ...prev,
        [outfitId]: { removing: false, removeError: "Couldn't remove this outfit." },
      }));
      showToast("Couldn't unsave outfit.", "error");
    }
  }

  // PATCH the outfit's socks (null = no socks) and show the result on the card.
  async function handlePickSocks(outfitId, sock) {
    try {
      const res = await apiClient.patch(`/outfits/${outfitId}/`, { socks: sock ? sock.id : null });
      setOutfits((prev) =>
        prev.map((o) =>
          o.id === outfitId
            ? { ...o, socks: res.data.socks ?? null, socks_details: res.data.socks_details ?? null }
            : o
        )
      );
      showToast(sock ? "Socks saved." : "Socks removed.", "success");
      return true;
    } catch (err) {
      console.error("Failed to save socks:", err);
      showToast("Couldn't save socks.", "error");
      return false;
    }
  }

  // Logs a wear for `date` (YYYY-MM-DD). Returns an error string, or "" on success.
  // POST /outfits/<id>/wear/ answers 201 for a new log and 200 if this outfit
  // was already logged on that day (one log per outfit per day).
  async function handleWore(outfitId, date) {
    try {
      const res = await apiClient.post(`/outfits/${outfitId}/wear/`, { date });
      if (res.status === 201) showToast(`Logged for ${formatDay(date)}`, "success");
      else showToast(`Already logged for ${formatDay(date)}.`, "success");
      return "";
    } catch (err) {
      console.error("Failed to log wear:", err);
      const detail = err.response?.data?.detail;
      const message =
        err.response?.status === 400 && typeof detail === "string"
          ? detail
          : "Couldn't log this outfit. Try again.";
      showToast("Couldn't log this outfit.", "error");
      return message;
    }
  }

  return (
    <div>
      <div className="outfit-header">
        <h1>Saved Outfits</h1>
        <p className="outfit-subtitle">Every outfit you've given a thumbs up.</p>
      </div>

      {status === "loading" && <LoadingState message="Loading your saved outfits…" />}

      {status === "error" && <ErrorState message={loadError} onRetry={() => setAttempt((n) => n + 1)} />}

      {status === "ready" && outfits.length === 0 && (
        <EmptyState
          title="No saved outfits yet"
          text="Give an outfit a thumbs up on the Create Outfit page and it'll show up here."
        >
          <Link to="/outfit" className="closet-empty-cta">
            Create an outfit
          </Link>
        </EmptyState>
      )}

      {status === "ready" && outfits.length > 0 && (
        <>
          <div className="outfit-list">
            {outfits.map((outfit) => (
              <SavedOutfitCard
                key={outfit.id}
                outfit={outfit}
                socksList={socksList}
                onPickSocks={(sock) => handlePickSocks(outfit.id, sock)}
                onUnsave={() => handleUnsave(outfit.id)}
                onWore={(date) => handleWore(outfit.id, date)}
                removing={rowState[outfit.id]?.removing ?? false}
                removeError={rowState[outfit.id]?.removeError ?? null}
              />
            ))}
          </div>

          {nextUrl && (
            <div className="saved-outfits-load-more">
              <button
                type="button"
                className="outfit-removal-btn"
                disabled={loadingMore}
                onClick={handleLoadMore}
              >
                {loadingMore ? "Loading…" : "Load more"}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}