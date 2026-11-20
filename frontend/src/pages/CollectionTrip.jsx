// One trip: /collections/:id
//
// GET    /api/collections/<id>/                 -> the trip (outfit_details = full outfits)
// PATCH  /api/collections/<id>/  {name, days}   -> rename / change days
// DELETE /api/collections/<id>/                 -> delete the trip (204)
// POST   /api/collections/<id>/add_outfit/      {outfit: <id>} -> updated trip
// POST   /api/collections/<id>/remove_outfit/   {outfit: <id>} -> updated trip
// The "Add outfit" picker lists the user's Saved Outfits (GET /api/outfits/?rating=UP, paginated).

import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import apiClient from "../api/client";
import { useToast } from "../ToastContext.jsx";
import { extractFieldErrors } from "../errors.js";
import { OutfitTiles } from "../OutfitTiles.jsx";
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

  useEffect(() => {
    let cancelled = false;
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
        setStatus("error");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function loadMore() {
    setLoadingMore(true);
    try {
      const res = await apiClient.get(next);
      setOutfits((prev) => [...prev, ...(res.data?.results ?? [])]);
      setNext(res.data?.next ?? null);
    } catch (err) {
      console.error("Failed to load more saved outfits:", err);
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

      {status === "loading" && <p className="closet-status">Loading saved outfits…</p>}
      {status === "error" && (
        <p className="closet-status closet-status-error">Couldn't load your saved outfits.</p>
      )}
      {status === "ready" && outfits.length === 0 && (
        <p className="closet-status">
          No saved outfits yet. Give an outfit a thumbs up on Create Outfit to save it.
        </p>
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

  if (status === "loading") return <p className="closet-status">Loading trip…</p>;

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
        <p className="closet-status closet-status-error">Couldn't load this trip.</p>
        <button type="button" className="upload-secondary-btn" onClick={() => setAttempt((n) => n + 1)}>
          Try again
        </button>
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
        <div className="closet-empty">
          <p>No outfits in this trip yet.</p>
          <p className="closet-empty-sub">Use "Add outfit" to pick from your saved outfits.</p>
        </div>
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
    </div>
  );
}
