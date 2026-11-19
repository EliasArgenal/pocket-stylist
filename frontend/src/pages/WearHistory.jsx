// Wear History screen: a month calendar of the outfits the user logged with
// "Wore this?" on Saved Outfits.
//
// GET /api/outfits/wear_log/?month=YYYY-MM -> a plain (unpaginated) list of
//   { id, outfit, outfit_details, date: "YYYY-MM-DD", created_at }
// where outfit_details is the full outfit (items with photos), so tapping a
// day needs no extra requests.
// DELETE /api/outfits/wear_log/<id>/ (204) removes one log entry.

import { useEffect, useMemo, useState } from "react";
import apiClient from "../api/client";
import { useToast } from "../ToastContext.jsx";
import { typeLabel } from "../itemTypes.js";

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

function capitalize(str) {
  if (!str) return "";
  return str.charAt(0).toUpperCase() + str.slice(1);
}

const pad = (n) => String(n).padStart(2, "0");

// Local-time helpers (toISOString would use UTC and can be a day off).
function dayKey(year, monthIndex, day) {
  return `${year}-${pad(monthIndex + 1)}-${pad(day)}`;
}

function todayKey() {
  const d = new Date();
  return dayKey(d.getFullYear(), d.getMonth(), d.getDate());
}

// "2026-11-10" -> "Nov 10" (built from the parts, so no timezone shift).
function formatDay(key) {
  const [y, m, d] = key.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

function formatLongDay(key) {
  const [y, m, d] = key.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
  });
}

function WornItemTile({ item }) {
  const imageUrl = item.processed_image_url || item.image_url;
  const base = item.item_type ? typeLabel(item.item_type) : item.category_display;
  const label = [item.color && capitalize(item.color), base].filter(Boolean).join(" ");
  // Socks are tracked as a pair count, so show it like the closet does.
  const qty = item.category === "SOCKS" ? ` x${item.quantity ?? 1}` : "";

  return (
    <div className="outfit-item">
      <div className="outfit-item-swatch">
        {imageUrl ? (
          <img src={imageUrl} alt={label || "Clothing item"} className="closet-card-image" />
        ) : (
          <span className="closet-card-image-fallback">No image</span>
        )}
      </div>
      <p className="outfit-item-label">
        {label || "Item"}
        {qty}
      </p>
    </div>
  );
}

function WornOutfitCard({ log, onRemove, removing, error }) {
  const outfit = log.outfit_details;
  const name = outfit?.name?.trim() ? outfit.name : "Custom Outfit";

  return (
    <article className="outfit-card">
      <div className="outfit-items">
        {(outfit?.item_details ?? []).map((item) => (
          <WornItemTile key={item.id} item={item} />
        ))}
      </div>
      <div className="outfit-name-field">
        <input type="text" value={name} disabled aria-label="Outfit name" />
      </div>
      <div className="outfit-card-footer">
        <button
          type="button"
          className="outfit-removal-btn outfit-removal-btn-confirm"
          onClick={onRemove}
          disabled={removing}
        >
          {removing ? "Removing…" : "Remove log"}
        </button>
        {error && <span className="outfit-feedback-note outfit-feedback-note-error">{error}</span>}
      </div>
    </article>
  );
}

export default function WearHistory() {
  const { showToast } = useToast();
  const now = new Date();
  const [view, setView] = useState({ year: now.getFullYear(), month: now.getMonth() }); // month: 0-11
  const [logs, setLogs] = useState([]);
  const [status, setStatus] = useState("loading"); // "loading" | "ready" | "error"
  const [selected, setSelected] = useState(todayKey());
  const [logState, setLogState] = useState({}); // per-log { removing, error }
  const [attempt, setAttempt] = useState(0); // bump to retry

  const monthParam = `${view.year}-${pad(view.month + 1)}`;
  const today = todayKey();

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");
    apiClient
      .get("/outfits/wear_log/", { params: { month: monthParam } })
      .then((res) => {
        if (cancelled) return;
        setLogs(Array.isArray(res.data) ? res.data : res.data?.results ?? []);
        setLogState({});
        setStatus("ready");
      })
      .catch((err) => {
        if (cancelled) return;
        console.error("Failed to load wear log:", err);
        setStatus("error");
      });
    return () => {
      cancelled = true;
    };
  }, [monthParam, attempt]);

  // date -> logs worn that day
  const logsByDay = useMemo(() => {
    const map = new Map();
    logs.forEach((log) => {
      if (!map.has(log.date)) map.set(log.date, []);
      map.get(log.date).push(log);
    });
    return map;
  }, [logs]);

  function changeMonth(delta) {
    const d = new Date(view.year, view.month + delta, 1);
    const next = { year: d.getFullYear(), month: d.getMonth() };
    setView(next);
    // Keep today selected when its month is shown; otherwise nothing selected.
    const nowKey = todayKey();
    setSelected(nowKey.startsWith(`${next.year}-${pad(next.month + 1)}`) ? nowKey : null);
  }

  async function removeLog(log) {
    setLogState((prev) => ({ ...prev, [log.id]: { removing: true, error: null } }));
    try {
      await apiClient.delete(`/outfits/wear_log/${log.id}/`);
      setLogs((prev) => prev.filter((l) => l.id !== log.id));
      showToast(`Removed from ${formatDay(log.date)}.`, "success");
    } catch (err) {
      console.error("Failed to remove wear log:", err);
      setLogState((prev) => ({
        ...prev,
        [log.id]: { removing: false, error: "Couldn't remove this entry." },
      }));
      showToast("Couldn't remove entry.", "error");
    }
  }

  // Calendar cells: leading blanks so day 1 lands on its weekday.
  const firstWeekday = new Date(view.year, view.month, 1).getDay();
  const daysInMonth = new Date(view.year, view.month + 1, 0).getDate();
  const cells = [
    ...Array.from({ length: firstWeekday }, () => null),
    ...Array.from({ length: daysInMonth }, (_, i) => i + 1),
  ];

  const monthTitle = new Date(view.year, view.month, 1).toLocaleDateString("en-US", {
    month: "long",
    year: "numeric",
  });
  const selectedLogs = selected ? logsByDay.get(selected) ?? [] : [];

  return (
    <div>
      <div className="closet-header">
        <h1>Wear History</h1>
      </div>

      <div className="wear-cal">
        <div className="wear-cal-nav">
          <button
            type="button"
            className="upload-secondary-btn"
            onClick={() => changeMonth(-1)}
            aria-label="Previous month"
          >
            ‹
          </button>
          <h2 className="wear-cal-title" aria-live="polite">
            {monthTitle}
          </h2>
          <button
            type="button"
            className="upload-secondary-btn"
            onClick={() => changeMonth(1)}
            aria-label="Next month"
          >
            ›
          </button>
        </div>

        <div className="wear-cal-grid" role="grid" aria-label={monthTitle}>
          {WEEKDAYS.map((w) => (
            <div key={w} className="wear-cal-weekday" role="columnheader">
              {w}
            </div>
          ))}
          {cells.map((day, i) => {
            if (day === null) return <div key={`blank-${i}`} className="wear-cal-blank" />;
            const key = dayKey(view.year, view.month, day);
            const count = logsByDay.get(key)?.length ?? 0;
            const classes = [
              "wear-cal-day",
              key === today ? "wear-cal-day-today" : "",
              key === selected ? "wear-cal-day-selected" : "",
              count > 0 ? "wear-cal-day-marked" : "",
            ]
              .filter(Boolean)
              .join(" ");
            return (
              <button
                key={key}
                type="button"
                className={classes}
                onClick={() => setSelected(key)}
                aria-pressed={key === selected}
                aria-label={`${formatDay(key)}${count > 0 ? `, ${count} outfit${count === 1 ? "" : "s"} worn` : ""}`}
              >
                <span>{day}</span>
                {count > 0 && <span className="wear-cal-dot" aria-hidden="true" />}
              </button>
            );
          })}
        </div>
      </div>

      {status === "loading" && <p className="closet-status">Loading wear history…</p>}

      {status === "error" && (
        <div>
          <p className="closet-status closet-status-error">
            Couldn't load your wear history. Make sure the backend is running and VITE_API_TOKEN is
            set (see src/api/client.js).
          </p>
          <button type="button" className="upload-secondary-btn" onClick={() => setAttempt((n) => n + 1)}>
            Try again
          </button>
        </div>
      )}

      {status === "ready" && logs.length === 0 && (
        <div className="closet-empty">
          <p>Nothing logged yet. Use "Wore this?" on a saved outfit.</p>
        </div>
      )}

      {status === "ready" && logs.length > 0 && !selected && (
        <p className="closet-status">Tap a day to see what you wore.</p>
      )}

      {status === "ready" && logs.length > 0 && selected && (
        <section className="wear-day">
          <h2 className="wear-day-title">{formatLongDay(selected)}</h2>
          {selectedLogs.length === 0 ? (
            <p className="closet-status">Nothing logged for this day.</p>
          ) : (
            <div className="outfit-list">
              {selectedLogs.map((log) => (
                <WornOutfitCard
                  key={log.id}
                  log={log}
                  onRemove={() => removeLog(log)}
                  removing={logState[log.id]?.removing === true}
                  error={logState[log.id]?.error}
                />
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
