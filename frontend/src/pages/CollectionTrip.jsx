// One trip: /collections/:id
//
// GET    /api/collections/<id>/                 -> the trip (outfit_details = full outfits)
// PATCH  /api/collections/<id>/  {name, days}   -> rename / change days
// DELETE /api/collections/<id>/                 -> delete the trip (204)
// POST   /api/collections/<id>/add_outfit/      {outfit: <id>} -> updated trip
// POST   /api/collections/<id>/remove_outfit/   {outfit: <id>} -> updated trip
// GET    /api/collections/<id>/packing_list/    -> { name, days, outfit_count, total_items,
//          groups: [{ category, items: [{ item, used_in }] }] } (see PackingList below)
// The "Add outfit" picker lists the user's Saved Outfits (GET /api/outfits/?rating=UP, paginated).

import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import apiClient from "../api/client";
import { useToast } from "../ToastContext.jsx";
import { extractFieldErrors, loadErrorMessage } from "../errors.js";
import { LoadingState, ErrorState, EmptyState } from "../PageStates.jsx";
import { OutfitTiles } from "../OutfitTiles.jsx";
import { typeLabel } from "../itemTypes.js";
import { MAX_TRIP_DAYS, validateTrip, daysLabel, outfitsLabel } from "./Collections.jsx";

function outfitName(outfit) {
  return outfit?.name?.trim() ? outfit.name : "Custom Outfit";
}

function EditTripForm({ trip, onSaved, onCancel }) {
  const { showToast } = useToast();
  const [name, setName] = useState(trip.name);
  const [days, setDays] = useState(String(trip.days));
  const [saving, setSaving] = useState(false);
  const [errors, setErrors] = useState([]);

  async function handleSubmit(e) {
    e.preventDefault();
    const result = validateTrip(name, days);
    if (result.errors) {
      setErrors(result.errors);
      return;
    }
    setSaving(true);
    setErrors([]);
    try {
      const res = await apiClient.patch(`/collections/${trip.id}/`, { name: result.name, days: result.days });
      onSaved(res.data);
      showToast("Trip updated.", "success");
    } catch (err) {
      console.error("Failed to update trip:", err);
      const messages = err.response?.status === 400 ? extractFieldErrors(err.response.data) : [];
      setErrors(messages.length > 0 ? messages : ["Couldn't update this trip. Try again."]);
      setSaving(false);
    }
  }

  return (
    <form className="upload-form trip-form" onSubmit={handleSubmit} noValidate>
      <div className="upload-field">
        <label htmlFor="trip-edit-name">Trip name</label>
        <input
          id="trip-edit-name"
          type="text"
          maxLength={100}
          value={name}
          onChange={(e) => setName(e.target.value)}
          disabled={saving}
        />
      </div>
      <div className="upload-field">
        <label htmlFor="trip-edit-days">Days (1–{MAX_TRIP_DAYS})</label>
        <div className="upload-qty">
          <input
            id="trip-edit-days"
            type="number"
            min="1"
            max={MAX_TRIP_DAYS}
            step="1"
            inputMode="numeric"
            value={days}
            onChange={(e) => setDays(e.target.value)}
            disabled={saving}
          />
        </div>
      </div>
      <div className="upload-link-actions">
        <button type="submit" className="upload-submit" disabled={saving}>
          {saving ? "Saving…" : "Save"}
        </button>
        <button type="button" className="upload-secondary-btn" onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </div>
      {errors.length > 0 && (
        <ul className="upload-error-list" role="alert">
          {errors.map((msg, i) => (
            <li key={i} className="upload-note upload-note-error">
              {msg}
            </li>
          ))}
        </ul>
      )}
    </form>
  );
}

// Lists Saved Outfits; "Add" puts one in the trip. Stays open so several can be added.
function OutfitPicker({ trip, onAdd, onClose }) {
  const [outfits, setOutfits] = useState([]);
  const [next, setNext] = useState(null);
  const [status, setStatus] = useState("loading");
  const [loadingMore, setLoadingMore] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [attempt, setAttempt] = useState(0); // bump to retry

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");
    apiClient
      .get("/outfits/", { params: { rating: "UP" } })
      .then((res) => {
        if (cancelled) return;
        setOutfits(res.data?.results ?? []);
        setNext(res.data?.next ?? null);
        setStatus("ready");
      })
      .catch((err) => {
        if (cancelled) return;
        console.error("Failed to load saved outfits:", err);
        setLoadError(loadErrorMessage(err, "your saved outfits"));
        setStatus("error");
      });
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  async function loadMore() {
    setLoadingMore(true);
    try {
      const res = await apiClient.get(next);
      setOutfits((prev) => [...prev, ...(res.data?.results ?? [])]);
      setNext(res.data?.next ?? null);
    } catch (err) {
      console.error("Failed to load more saved outfits:", err);
      setError("Couldn't load more saved outfits. Try again.");
    } finally {
      setLoadingMore(false);
    }
  }

  async function handleAdd(outfit) {
    setBusyId(outfit.id);
    setError("");
    const ok = await onAdd(outfit);
    if (!ok) setError("Couldn't add that outfit. Try again.");
    setBusyId(null);
  }

  return (
    <section className="trip-picker" aria-label="Add a saved outfit">
      <div className="trip-picker-header">
        <h2>Add from Saved Outfits</h2>
        <button type="button" className="upload-secondary-btn" onClick={onClose}>
          Done
        </button>
      </div>

      {status === "loading" && <LoadingState message="Loading saved outfits…" />}
      {status === "error" && <ErrorState message={loadError} onRetry={() => setAttempt((n) => n + 1)} />}
      {status === "ready" && outfits.length === 0 && (
        <EmptyState
          title="No saved outfits yet"
          text="Give an outfit a thumbs up on Create Outfit to save it, then add it here."
        >
          <Link to="/outfit" className="closet-empty-cta">
            Create an outfit
          </Link>
        </EmptyState>
      )}
      {error && <p className="outfit-feedback-note outfit-feedback-note-error">{error}</p>}

      <div className="outfit-list">
        {outfits.map((outfit) => {
          const added = trip.outfits.includes(outfit.id);
          return (
            <article key={outfit.id} className="outfit-card">
              <OutfitTiles outfit={outfit} />
              <div className="outfit-name-field">
                <input type="text" value={outfitName(outfit)} disabled aria-label="Outfit name" />
              </div>
              <div className="outfit-card-footer">
                <button
                  type="button"
                  className="outfit-removal-btn outfit-removal-btn-confirm"
                  disabled={added || busyId === outfit.id}
                  onClick={() => handleAdd(outfit)}
                >
                  {added ? "Added" : busyId === outfit.id ? "Adding…" : "Add"}
                </button>
              </div>
            </article>
          );
        })}
      </div>

      {next && (
        <button
          type="button"
          className="upload-secondary-btn saved-outfits-load-more"
          onClick={loadMore}
          disabled={loadingMore}
        >
          {loadingMore ? "Loading…" : "Load more"}
        </button>
      )}
    </section>
  );
}

const CATEGORY_HEADINGS = {
  TOP: "Tops",
  BOTTOM: "Bottoms",
  SHOES: "Shoes",
  OUTERWEAR: "Outerwear",
  SOCKS: "Socks",
  ACCESSORY: "Accessories",
};

function capitalize(str) {
  if (!str) return "";
  return str.charAt(0).toUpperCase() + str.slice(1);
}

function packingName(item) {
  const base = item.item_type ? typeLabel(item.item_type) : item.category_display;
  return [item.color && capitalize(item.color), base].filter(Boolean).join(" ") || "Item";
}

// Everything to pack for the trip: each unique item across the trip's
// outfits (a shared item shows once, with how many outfits use it), grouped
// by category. The backend sends the groups already ordered, empty ones left
// out, most-used items first. Ticking items off is kept in this page only.
function PackingList({ tripId, outfitIds }) {
  const [data, setData] = useState(null);
  const [status, setStatus] = useState("loading"); // "loading" | "ready" | "error"
  const [checked, setChecked] = useState(() => new Set());
  const [attempt, setAttempt] = useState(0);
  const [loadError, setLoadError] = useState("");

  // Refetch whenever the trip's outfits change (add / remove).
  const outfitsKey = outfitIds.join(",");

  useEffect(() => {
    let cancelled = false;
    setStatus((prev) => (prev === "ready" ? "ready" : "loading"));
    apiClient
      .get(`/collections/${tripId}/packing_list/`)
      .then((res) => {
        if (cancelled) return;
        setData(res.data);
        setStatus("ready");
      })
      .catch((err) => {
        if (cancelled) return;
        console.error("Failed to load packing list:", err);
        setLoadError(loadErrorMessage(err, "the packing list"));
        // Keep showing the last good list if a refresh fails.
        setStatus((prev) => (prev === "ready" ? "ready" : "error"));
      });
    return () => {
      cancelled = true;
    };
  }, [tripId, outfitsKey, attempt]);

  function toggle(itemId) {
    setChecked((prev) => {
      const next = new Set(prev);
      if (next.has(itemId)) next.delete(itemId);
      else next.add(itemId);
      return next;
    });
  }

  const groups = data?.groups ?? [];
  const total = data?.total_items ?? 0;
  const packed = groups.reduce(
    (n, g) => n + g.items.filter((entry) => checked.has(entry.item.id)).length,
    0
  );

  return (
    <section className="packing" aria-label="Packing list">
      <h2 className="packing-title">Packing list</h2>

      {status === "loading" && <LoadingState message="Loading packing list…" />}

      {status === "error" && <ErrorState message={loadError} onRetry={() => setAttempt((n) => n + 1)} />}

      {status === "ready" && total === 0 && (
        <EmptyState title="Nothing to pack yet" text="Add outfits to this trip to see what to pack" />
      )}

      {status === "ready" && total > 0 && (
        <>
          <p className="packing-total">
            <strong>
              {total} item{total === 1 ? "" : "s"} for {data.days} day{data.days === 1 ? "" : "s"}
            </strong>
            <span className="packing-progress">
              {" "}
              · {packed} of {total} packed
            </span>
          </p>

          {groups.map((group) => (
            <div key={group.category} className="packing-group">
              <h3 className="packing-group-title">{CATEGORY_HEADINGS[group.category] ?? capitalize(group.category.toLowerCase())}</h3>
              <ul className="packing-items">
                {group.items.map(({ item, used_in }) => {
                  const imageUrl = item.processed_image_url || item.image_url;
                  const name = packingName(item);
                  const done = checked.has(item.id);
                  return (
                    <li key={item.id} className={`packing-item${done ? " packing-item-done" : ""}`}>
                      <label className="packing-item-label">
                        <input
                          type="checkbox"
                          checked={done}
                          onChange={() => toggle(item.id)}
                          aria-label={`Packed: ${name}`}
                        />
                        <span className="packing-item-photo">
                          {imageUrl ? (
                            <img src={imageUrl} alt="" className="closet-card-image" />
                          ) : (
                            <span className="closet-card-image-fallback">No image</span>
                          )}
                        </span>
                        <span className="packing-item-text">
                          <span className="packing-item-name">{name}</span>
                          <span className="packing-item-used">
                            used in {used_in} outfit{used_in === 1 ? "" : "s"}
                          </span>
                        </span>
                      </label>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </>
      )}
    </section>
  );
}

export default function CollectionTrip() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { showToast } = useToast();

  const [trip, setTrip] = useState(null);
  const [status, setStatus] = useState("loading"); // "loading" | "ready" | "notfound" | "error"
  const [editing, setEditing] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [removingId, setRemovingId] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");
    apiClient
      .get(`/collections/${id}/`)
      .then((res) => {
        if (cancelled) return;
        setTrip(res.data);
        setStatus("ready");
      })
      .catch((err) => {
        if (cancelled) return;
        console.error("Failed to load trip:", err);
        setLoadError(loadErrorMessage(err, "this trip"));
        setStatus(err.response?.status === 404 ? "notfound" : "error");
      });
    return () => {
      cancelled = true;
    };
  }, [id, attempt]);

  // Returns true on success. The endpoint answers with the updated trip.
  async function addOutfit(outfit) {
    try {
      const res = await apiClient.post(`/collections/${id}/add_outfit/`, { outfit: outfit.id });
      setTrip(res.data);
      showToast(`Added to ${res.data.name}.`, "success");
      return true;
    } catch (err) {
      console.error("Failed to add outfit to trip:", err);
      showToast("Couldn't add outfit.", "error");
      return false;
    }
  }

  async function removeOutfit(outfit) {
    setRemovingId(outfit.id);
    try {
      const res = await apiClient.post(`/collections/${id}/remove_outfit/`, { outfit: outfit.id });
      setTrip(res.data);
      showToast("Outfit removed from the trip.", "success");
    } catch (err) {
      console.error("Failed to remove outfit from trip:", err);
      showToast("Couldn't remove outfit.", "error");
    } finally {
      setRemovingId(null);
    }
  }

  async function deleteTrip() {
    setDeleting(true);
    try {
      await apiClient.delete(`/collections/${id}/`);
      showToast(`Deleted "${trip.name}".`, "success");
      navigate("/collections");
    } catch (err) {
      console.error("Failed to delete trip:", err);
      showToast("Couldn't delete trip.", "error");
      setDeleting(false);
    }
  }

  if (status === "loading") return <LoadingState message="Loading trip…" />;

  if (status === "notfound") {
    return (
      <div className="closet-empty">
        <p>That trip doesn't exist (it may have been deleted).</p>
        <Link to="/collections" className="upload-secondary-btn trip-back-link">
          Back to trips
        </Link>
      </div>
    );
  }

  if (status === "error") {
    return (
      <div>
        <Link to="/collections" className="trip-back">
          ← All trips
        </Link>
        <ErrorState message={loadError} onRetry={() => setAttempt((n) => n + 1)} />
      </div>
    );
  }

  const outfits = trip.outfit_details ?? [];

  return (
    <div>
      <Link to="/collections" className="trip-back">
        ← All trips
      </Link>

      {editing ? (
        <EditTripForm
          trip={trip}
          onSaved={(updated) => {
            setTrip(updated);
            setEditing(false);
          }}
          onCancel={() => setEditing(false)}
        />
      ) : (
        <div className="closet-header">
          <div>
            <h1>{trip.name}</h1>
            <p className="trip-card-meta">
              {daysLabel(trip.days)}
              <span className="dot">·</span>
              {outfitsLabel(outfits.length)}
            </p>
          </div>
          <div className="trip-actions">
            <button type="button" className="upload-secondary-btn" onClick={() => setEditing(true)}>
              Edit
            </button>
            <button
              type="button"
              className="upload-secondary-btn"
              onClick={() => setConfirmingDelete(true)}
              disabled={confirmingDelete}
            >
              Delete
            </button>
          </div>
        </div>
      )}

      {confirmingDelete && (
        <div className="outfit-removal-confirm" role="alertdialog" aria-label="Delete this trip?">
          <p className="outfit-removal-text">Delete this trip? Your saved outfits stay saved.</p>
          <div className="outfit-removal-actions">
            <button
              type="button"
              className="outfit-removal-btn outfit-removal-btn-confirm"
              onClick={deleteTrip}
              disabled={deleting}
            >
              {deleting ? "Deleting…" : "Yes, delete"}
            </button>
            <button
              type="button"
              className="outfit-removal-btn"
              onClick={() => setConfirmingDelete(false)}
              disabled={deleting}
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {!pickerOpen && (
        <button type="button" className="upload-submit trip-add-btn" onClick={() => setPickerOpen(true)}>
          Add outfit
        </button>
      )}

      {pickerOpen && <OutfitPicker trip={trip} onAdd={addOutfit} onClose={() => setPickerOpen(false)} />}

      {outfits.length === 0 ? (
        <EmptyState title="No outfits in this trip yet" text={'Pick some of your saved outfits to pack for this trip.'}>
          <button
            type="button"
            className="closet-empty-cta closet-empty-cta-button"
            onClick={() => setPickerOpen(true)}
          >
            Add outfit
          </button>
        </EmptyState>
      ) : (
        <div className="outfit-list trip-outfits">
          {outfits.map((outfit) => (
            <article key={outfit.id} className="outfit-card">
              <OutfitTiles outfit={outfit} />
              <div className="outfit-name-field">
                <input type="text" value={outfitName(outfit)} disabled aria-label="Outfit name" />
              </div>
              <div className="outfit-card-footer">
                <button
                  type="button"
                  className="outfit-removal-btn outfit-removal-btn-confirm"
                  onClick={() => removeOutfit(outfit)}
                  disabled={removingId === outfit.id}
                >
                  {removingId === outfit.id ? "Removing…" : "Remove"}
                </button>
              </div>
            </article>
          ))}
        </div>
      )}

      <PackingList tripId={trip.id} outfitIds={trip.outfits} />
    </div>
  );
}
