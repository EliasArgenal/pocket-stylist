// "Add socks" card + sock picker for an outfit.
//
// Socks are optional and never affect which outfits get generated. An outfit
// stores them as `socks: <item id>` (null = no socks); the API sends back
// `socks_details`, the full sock item with its photo.
//
//   useSocksList()  -> the user's socks (closet items with category SOCKS)
//   <SocksControl>  -> the small extra card in the outfit's tile row. Clicking
//                      it opens the picker; with no socks in the closet it
//                      links to the Upload page instead.

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import apiClient from "./api/client";
import { LoadingState, ErrorState } from "./PageStates.jsx";

function capitalize(str) {
  if (!str) return "";
  return str.charAt(0).toUpperCase() + str.slice(1);
}

function sockLabel(sock) {
  return `${[sock.color && capitalize(sock.color), "Socks"].filter(Boolean).join(" ")} x${sock.quantity ?? 1}`;
}

// Loads the closet once and keeps only the socks. (The closet list isn't
// paginated or filterable by category, so it's filtered here.)
export function useSocksList() {
  const [socks, setSocks] = useState([]);
  const [status, setStatus] = useState("loading"); // "loading" | "ready" | "error"
  const [attempt, setAttempt] = useState(0); // bump to retry

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");
    apiClient
      .get("/closet/items/")
      .then((res) => {
        if (cancelled) return;
        const all = Array.isArray(res.data) ? res.data : res.data?.results ?? [];
        setSocks(all.filter((item) => item.category === "SOCKS"));
        setStatus("ready");
      })
      .catch((err) => {
        if (cancelled) return;
        console.error("Failed to load socks:", err);
        setStatus("error");
      });
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  return { socks, status, retry: () => setAttempt((n) => n + 1) };
}

function SockPhoto({ sock }) {
  const imageUrl = sock.processed_image_url || sock.image_url;
  return imageUrl ? (
    <img src={imageUrl} alt="" className="closet-card-image" />
  ) : (
    <span className="closet-card-image-fallback">No image</span>
  );
}

// value: the currently chosen sock item (socks_details) or null.
// onPick(sockItemOrNull) -> Promise<boolean> (true = saved / accepted).
export function SocksControl({ socksList, value, onPick, disabled = false }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const { socks, status } = socksList;

  // No socks in the closet (and none chosen): the card leads to Upload.
  if (status === "ready" && socks.length === 0 && !value) {
    return (
      <Link to="/upload" className="outfit-item outfit-item-add" title="Upload a pair of socks first">
        <div className="outfit-item-swatch outfit-item-swatch-add">
          <span aria-hidden="true">+</span>
        </div>
        <p className="outfit-item-label">Add socks (upload some first)</p>
      </Link>
    );
  }

  async function choose(sock) {
    setBusy(true);
    setError("");
    const ok = await onPick(sock);
    setBusy(false);
    if (ok) setOpen(false);
    else setError("Couldn't save the socks. Try again.");
  }

  return (
    <>
      <button
        type="button"
        className="outfit-item outfit-item-add"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        disabled={disabled}
      >
        <div className={`outfit-item-swatch${value ? "" : " outfit-item-swatch-add"}`}>
          {value ? <SockPhoto sock={value} /> : <span aria-hidden="true">+</span>}
        </div>
        <p className="outfit-item-label">{value ? sockLabel(value) : "Add socks"}</p>
      </button>

      {open && (
        <div className="socks-picker" role="group" aria-label="Pick socks for this outfit">
          <p className="socks-picker-title">Pick socks (optional)</p>

          {status === "loading" && <LoadingState message="Loading your socks…" />}
          {status === "error" && <ErrorState message="Couldn't load your socks." onRetry={socksList.retry} />}

          {status === "ready" && (
            <div className="socks-picker-options">
              <button
                type="button"
                className={`socks-option${!value ? " socks-option-selected" : ""}`}
                aria-pressed={!value}
                disabled={busy}
                onClick={() => choose(null)}
              >
                <span className="socks-option-none">No socks</span>
              </button>
              {socks.map((sock) => (
                <button
                  key={sock.id}
                  type="button"
                  className={`socks-option${value?.id === sock.id ? " socks-option-selected" : ""}`}
                  aria-pressed={value?.id === sock.id}
                  disabled={busy}
                  onClick={() => choose(sock)}
                >
                  <span className="socks-option-photo">
                    <SockPhoto sock={sock} />
                  </span>
                  <span className="socks-option-label">{sockLabel(sock)}</span>
                </button>
              ))}
            </div>
          )}

          {error && <p className="outfit-feedback-note outfit-feedback-note-error">{error}</p>}
        </div>
      )}
    </>
  );
}
