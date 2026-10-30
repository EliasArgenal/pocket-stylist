// TODO (Irineo): Upload screen.
// Should let the user pick a photo and POST it to /api/closet/items/
// (multipart/form-data) via apiClient, then show the tagging result.

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import apiClient from "../api/client";
import { useToast } from "../ToastContext.jsx";

function capitalize(str) {
  if (!str) return "";
  return str.charAt(0).toUpperCase() + str.slice(1);
}

// Turns DRF's { field: [msg, ...], ... } error shape into a flat list
// of "Field: message" strings. Not tied to any specific field or
// message text — works for whatever the serializer sends.
function extractFieldErrors(data) {
  if (!data || typeof data !== "object") return [];
  return Object.entries(data).flatMap(([field, messages]) => {
    const list = Array.isArray(messages) ? messages : [messages];
    const label = capitalize(field);
    return list.map((msg) => `${label}: ${msg}`);
  });
}

const CATEGORY_OPTIONS = [
  { value: "TOP", label: "Top" },
  { value: "BOTTOM", label: "Bottom" },
  { value: "SHOES", label: "Shoes" },
  { value: "OUTERWEAR", label: "Outerwear" },
  { value: "ACCESSORY", label: "Accessory" },
  { value: "SOCKS", label: "Socks" },
];

const MAX_BATCH = 10;

// Batch import: pick up to 10 photos, they upload one at a time (so the
// auto-tagger never gets swamped) and each gets its own result line.
// Category and color are always auto-detected here.
function BatchUpload() {
  const { showToast } = useToast();
  const [files, setFiles] = useState([]);
  const [notice, setNotice] = useState("");
  const [running, setRunning] = useState(false);
  // One entry per file: "pending" | "uploading" | "done" | "failed"
  const [results, setResults] = useState([]);
  const [inputKey, setInputKey] = useState(0); // bump to clear the file input

  function handlePick(e) {
    const picked = Array.from(e.target.files ?? []);
    setResults([]);
    if (picked.length > MAX_BATCH) {
      setNotice(`You picked ${picked.length} photos — only the first ${MAX_BATCH} will be uploaded. Do the rest in another batch.`);
    } else {
      setNotice("");
    }
    setFiles(picked.slice(0, MAX_BATCH));
  }

  function setResult(i, patch) {
    setResults((prev) => prev.map((r, idx) => (idx === i ? { ...r, ...patch } : r)));
  }

  async function handleUpload() {
    if (files.length === 0 || running) return;
    setRunning(true);
    setResults(files.map((f) => ({ name: f.name, state: "pending", message: "" })));

    let ok = 0;
    for (let i = 0; i < files.length; i += 1) {
      setResult(i, { state: "uploading" });
      const formData = new FormData();
      formData.append("image", files[i]);
      try {
        await apiClient.post("/closet/items/", formData);
        ok += 1;
        setResult(i, { state: "done" });
      } catch (err) {
        console.error("Batch upload failed for", files[i].name, err);
        let message = "Something went wrong.";
        if (err.response?.status === 401) message = "Not authenticated.";
        else if (err.response?.status === 400) {
          const msgs = extractFieldErrors(err.response.data);
          if (msgs.length > 0) message = msgs.join(" ");
        }
        setResult(i, { state: "failed", message });
      }
    }

    setRunning(false);
    setFiles([]);
    setInputKey((k) => k + 1);
    const failed = files.length - ok;
    if (failed === 0) showToast(`${ok} item${ok === 1 ? "" : "s"} added to your closet.`, "success");
    else showToast(`${ok} added, ${failed} failed — see the list below.`, "error");
  }

  return (
    <section className="upload-form upload-batch">
      <div className="upload-header">
        <h2>Batch upload</h2>
        <p className="upload-subtitle">
          Import a bunch of items at once — up to {MAX_BATCH} photos at a time.
          Category and color are detected automatically.
        </p>
      </div>

      <div className="upload-field">
        <label htmlFor="upload-batch-photos">Photos</label>
        <input
          key={inputKey}
          id="upload-batch-photos"
          type="file"
          multiple
          accept="image/jpeg,image/png,image/webp"
          onChange={handlePick}
          disabled={running}
        />
        {files.length > 0 && (
          <p className="upload-filename">
            {files.length} photo{files.length === 1 ? "" : "s"} selected
          </p>
        )}
      </div>

      {notice && <p className="upload-note">{notice}</p>}

      <button
        type="button"
        className="upload-submit"
        onClick={handleUpload}
        disabled={running || files.length === 0}
      >
        {running ? "Uploading…" : files.length > 0 ? `Upload ${files.length} photo${files.length === 1 ? "" : "s"}` : "Choose photos first"}
      </button>

      {running && (
        <div className="upload-progress" role="status" aria-live="polite">
          <span className="upload-spinner" aria-hidden="true" />
          <span>
            Uploading {results.filter((r) => r.state === "done" || r.state === "failed").length + 1} of{" "}
            {results.length} — tagging takes a few seconds each…
          </span>
        </div>
      )}

      {results.length > 0 && (
        <ul className="upload-error-list">
          {results.map((r, i) => (
            <li key={i} className={`upload-note${r.state === "failed" ? " upload-note-error" : ""}`}>
              {r.state === "done" && "✓ "}
              {r.state === "failed" && "✗ "}
              {r.state === "uploading" && "… "}
              {r.name}
              {r.state === "failed" && ` — ${r.message}`}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export default function Upload() {
  const navigate = useNavigate();
  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [category, setCategory] = useState("");
  const [color, setColor] = useState("");
  // Kept as a string so the field can be cleared while typing; it's
  // parsed and checked (whole number, >= 1) on submit. Only used when
  // the category is SOCKS.
  const [quantity, setQuantity] = useState("1");
  const [submitting, setSubmitting] = useState(false);
  const [submitErrors, setSubmitErrors] = useState([]); // array of display strings

  const { showToast } = useToast();

  const isSocks = category === "SOCKS";

  function stepQuantity(delta) {
    const current = parseInt(quantity, 10);
    const base = Number.isNaN(current) ? 1 : current;
    setQuantity(String(Math.max(1, base + delta)));
  }

  function handleFileChange(e) {
    const selected = e.target.files?.[0] ?? null;
    setFile(selected);

    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(selected ? URL.createObjectURL(selected) : null);
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setSubmitErrors([]);

    if (!file) {
      setSubmitErrors(["Please choose a photo."]);
      return;
    }

    // The backend's quantity field is a PositiveIntegerField, which
    // allows 0 -- so the "at least 1" rule is enforced here.
    let quantityValue = 1;
    if (isSocks) {
      quantityValue = Number(quantity);
      if (!Number.isInteger(quantityValue) || quantityValue < 1) {
        setSubmitErrors(["Quantity must be a whole number of at least 1."]);
        return;
      }
    }

    const formData = new FormData();
    formData.append("image", file);
    // Category is optional too — if left on "Auto-detect", the backend
    // works it out from the photo. A category picked here always wins.
    if (category) formData.append("category", category);
    // Quantity only applies to socks (a pair count); everything else
    // keeps the backend default of 1.
    if (isSocks) formData.append("quantity", String(quantityValue));
    // Color is optional — the backend auto-fills it from the photo if
    // left blank, so only send it when the user actually typed one.
    if (color) formData.append("color", color);

    setSubmitting(true);
    try {
      await apiClient.post("/closet/items/", formData);
      showToast("Item added to your closet.", "success");
      navigate("/");
    } catch (err) {
      console.error("Failed to add closet item:", err);

      // The inline error list below already gives specific, per-field
      // detail (or the auth hint) -- a generic error toast on top of
      // that would just be noise, so only the success path toasts here.
      if (err.response?.status === 401) {
        setSubmitErrors([
          "Not authenticated — set VITE_API_TOKEN in your .env (see src/api/client.js).",
        ]);
      } else if (err.response?.status === 400) {
        const messages = extractFieldErrors(err.response.data);
        setSubmitErrors(
          messages.length > 0 ? messages : ["Something went wrong adding this item."]
        );
      } else {
        setSubmitErrors(["Something went wrong adding this item. Check the console for details."]);
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div>
      <div className="upload-header">
        <h1>Add an Item</h1>
        <p className="upload-subtitle">
          Upload a photo and tag it manually for now — auto-tagging fills in
          anything you leave blank.
        </p>
      </div>

      <form className="upload-form" onSubmit={handleSubmit}>
        <div className="upload-field">
          <label htmlFor="upload-photo">Photo</label>
          <div className="upload-dropzone">
            {previewUrl ? (
              <img src={previewUrl} alt="Selected item preview" className="upload-preview" />
            ) : (
              <span className="upload-dropzone-hint">No photo selected</span>
            )}
            <input
              id="upload-photo"
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={handleFileChange}
              disabled={submitting}
            />
          </div>
          {file && <p className="upload-filename">{file.name}</p>}
        </div>

        <div className="upload-field">
          <label htmlFor="upload-category">Category (optional)</label>
          <select
            id="upload-category"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            disabled={submitting}
          >
            <option value="">Auto-detect</option>
            {CATEGORY_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        {isSocks && (
          <div className="upload-field">
            <label htmlFor="upload-quantity">Quantity</label>
            <div className="upload-qty">
              <button
                type="button"
                className="upload-qty-btn"
                aria-label="Decrease quantity"
                onClick={() => stepQuantity(-1)}
                disabled={submitting || (parseInt(quantity, 10) || 1) <= 1}
              >
                −
              </button>
              <input
                id="upload-quantity"
                type="number"
                min="1"
                step="1"
                inputMode="numeric"
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
                disabled={submitting}
              />
              <button
                type="button"
                className="upload-qty-btn"
                aria-label="Increase quantity"
                onClick={() => stepQuantity(1)}
                disabled={submitting}
              >
                +
              </button>
            </div>
          </div>
        )}

        <div className="upload-field">
          <label htmlFor="upload-color">Color (optional)</label>
          <input
            id="upload-color"
            type="text"
            placeholder="e.g. Navy — leave blank to auto-detect"
            value={color}
            onChange={(e) => setColor(e.target.value)}
            disabled={submitting}
          />
        </div>

        <button type="submit" className="upload-submit" disabled={submitting}>
          {submitting ? "Adding…" : "Add to Closet"}
        </button>

        {submitting && (
          <div className="upload-progress" role="status" aria-live="polite">
            <span className="upload-spinner" aria-hidden="true" />
            <span>Uploading and tagging your photo — this can take a few seconds…</span>
          </div>
        )}

        {submitErrors.length > 0 && (
          <ul className="upload-error-list" role="alert">
            {submitErrors.map((msg, i) => (
              <li key={i} className="upload-note upload-note-error">
                {msg}
              </li>
            ))}
          </ul>
        )}
      </form>

      <BatchUpload />
    </div>
  );
}