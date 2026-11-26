// Collections tab: the user's trips.
//
// GET  /api/collections/  -> paginated: { count, next, previous, results: [trip] }
// POST /api/collections/  {name, days}  (days 1-60) -> the new trip
// Each trip: { id, name, days, outfits: [ids], outfit_details: [full outfits] }
// Opening a trip goes to /collections/:id (see CollectionTrip.jsx).

import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import apiClient from "../api/client";
import { useToast } from "../ToastContext.jsx";
import { extractFieldErrors, loadErrorMessage } from "../errors.js";
import { LoadingState, ErrorState, EmptyState } from "../PageStates.jsx";

export const MAX_TRIP_DAYS = 60;

// Shared by "New trip" here and "Edit trip" on the trip page.
// Returns { name, days } when valid, or { errors: [...] }.
export function validateTrip(name, days) {
  const errors = [];
  const trimmed = name.trim();
  const daysNumber = Number(days);
  if (!trimmed) errors.push("Give the trip a name.");
  else if (trimmed.length > 100) errors.push("The name can be at most 100 characters.");
  if (!Number.isInteger(daysNumber) || daysNumber < 1 || daysNumber > MAX_TRIP_DAYS) {
    errors.push(`Days must be a whole number from 1 to ${MAX_TRIP_DAYS}.`);
  }
  return errors.length > 0 ? { errors } : { name: trimmed, days: daysNumber };
}

export function daysLabel(days) {
  return `${days} day${days === 1 ? "" : "s"}`;
}

export function outfitsLabel(count) {
  return `${count} outfit${count === 1 ? "" : "s"}`;
}

function TripCard({ trip }) {
  return (
    <Link to={`/collections/${trip.id}`} className="trip-card">
      <p className="trip-card-name">{trip.name}</p>
      <p className="trip-card-meta">
        {daysLabel(trip.days)}
        <span className="dot">·</span>
        {outfitsLabel(trip.outfits?.length ?? 0)}
      </p>
    </Link>
  );
}

function NewTripForm({ onCancel }) {
  const navigate = useNavigate();
  const { showToast } = useToast();
  const [name, setName] = useState("");
  const [days, setDays] = useState("3");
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
      const res = await apiClient.post("/collections/", { name: result.name, days: result.days });
      showToast(`Created "${res.data.name}".`, "success");
      navigate(`/collections/${res.data.id}`); // straight to the trip, to add outfits
    } catch (err) {
      console.error("Failed to create trip:", err);
      const messages = err.response?.status === 400 ? extractFieldErrors(err.response.data) : [];
      setErrors(messages.length > 0 ? messages : ["Couldn't create this trip. Try again."]);
      setSaving(false);
    }
  }

  return (
    <form className="upload-form trip-form" onSubmit={handleSubmit} noValidate>
      <div className="upload-field">
        <label htmlFor="trip-name">Trip name</label>
        <input
          id="trip-name"
          type="text"
          maxLength={100}
          placeholder="e.g. Cancun"
          value={name}
          onChange={(e) => setName(e.target.value)}
          disabled={saving}
          autoFocus
        />
      </div>
      <div className="upload-field">
        <label htmlFor="trip-days">Days (1–{MAX_TRIP_DAYS})</label>
        <div className="upload-qty">
          <input
            id="trip-days"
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
          {saving ? "Creating…" : "Create trip"}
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

export default function Collections() {
  const [trips, setTrips] = useState([]);
  const [next, setNext] = useState(null);
  const [status, setStatus] = useState("loading"); // "loading" | "ready" | "error"
  const [loadingMore, setLoadingMore] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [loadError, setLoadError] = useState("");
  const { showToast } = useToast();

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");
    apiClient
      .get("/collections/")
      .then((res) => {
        if (cancelled) return;
        setTrips(res.data?.results ?? []);
        setNext(res.data?.next ?? null);
        setStatus("ready");
      })
      .catch((err) => {
        if (cancelled) return;
        console.error("Failed to load trips:", err);
        setLoadError(loadErrorMessage(err, "your trips"));
        setStatus("error");
      });
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  async function loadMore() {
    if (!next) return;
    setLoadingMore(true);
    try {
      const res = await apiClient.get(next); // `next` is the full URL of the next page
      setTrips((prev) => [...prev, ...(res.data?.results ?? [])]);
      setNext(res.data?.next ?? null);
    } catch (err) {
      console.error("Failed to load more trips:", err);
      showToast("Couldn't load more trips. Try again.", "error");
    } finally {
      setLoadingMore(false);
    }
  }

  return (
    <div>
      <div className="closet-header">
        <h1>Collections</h1>
        {!showForm && (
          <button type="button" className="upload-submit trip-new-btn" onClick={() => setShowForm(true)}>
            New trip
          </button>
        )}
      </div>

      {showForm && <NewTripForm onCancel={() => setShowForm(false)} />}

      {status === "loading" && <LoadingState message="Loading trips…" />}

      {status === "error" && <ErrorState message={loadError} onRetry={() => setAttempt((n) => n + 1)} />}

      {status === "ready" && trips.length === 0 && !showForm && (
        <EmptyState title="No trips yet" text="Create a trip to plan which saved outfits to pack.">
          <button type="button" className="closet-empty-cta closet-empty-cta-button" onClick={() => setShowForm(true)}>
            New trip
          </button>
        </EmptyState>
      )}

      {status === "ready" && trips.length > 0 && (
        <>
          <div className="trip-grid">
            {trips.map((trip) => (
              <TripCard key={trip.id} trip={trip} />
            ))}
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
        </>
      )}
    </div>
  );
}
