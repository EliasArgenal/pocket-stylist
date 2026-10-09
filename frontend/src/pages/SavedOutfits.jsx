// Saved Outfits screen.
//
// Lists every outfit the user has thumbs-up'd, via
// GET /api/outfits/?rating=UP. DRF paginates this (20/page), so the
// response is { results: [...], next, previous, count } rather than a
// bare array -- results start in state and more pages are appended as
// the user clicks "Load more" (next page's full URL comes straight from
// res.data.next, so it's just passed back into apiClient.get()).

import { useEffect, useState } from "react";
import apiClient from "../api/client";
import { useToast } from "../ToastContext.jsx";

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

function SavedOutfitCard({ outfit, onUnsave, removing, removeError }) {
  const displayName = outfit.name?.trim() ? outfit.name : "Custom Outfit";

  return (
    <article className="outfit-card">
      <div className="outfit-items">
        {outfit.item_details.map((item) => (
          <SavedOutfitItemTile key={item.id} item={item} />
        ))}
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
        {removeError && (
          <span className="outfit-feedback-note outfit-feedback-note-error">{removeError}</span>
        )}
      </div>
    </article>
  );
}

export default function SavedOutfits() {
  const [outfits, setOutfits] = useState([]);
  const [status, setStatus] = useState("loading"); // "loading" | "ready" | "error"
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
        if (!cancelled) setStatus("error");
      });

    return () => {
      cancelled = true;
    };
  }, []);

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

  return (
    <div>
      <div className="outfit-header">
        <h1>Saved Outfits</h1>
        <p className="outfit-subtitle">Every outfit you've given a thumbs up.</p>
      </div>

      {status === "loading" && <p className="closet-status">Loading your saved outfits…</p>}

      {status === "error" && (
        <p className="closet-status closet-status-error">
          Couldn't load your saved outfits. Make sure the backend is running and
          VITE_API_TOKEN is set (see src/api/client.js).
        </p>
      )}

      {status === "ready" && outfits.length === 0 && (
        <div className="closet-empty">
          <p className="closet-empty-title">No saved outfits yet</p>
          <p className="closet-empty-text">
            Give an outfit a thumbs up on the Create Outfit page and it'll show up here.
          </p>
        </div>
      )}

      {status === "ready" && outfits.length > 0 && (
        <>
          <div className="outfit-list">
            {outfits.map((outfit) => (
              <SavedOutfitCard
                key={outfit.id}
                outfit={outfit}
                onUnsave={() => handleUnsave(outfit.id)}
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