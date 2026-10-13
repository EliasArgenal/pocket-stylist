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
];

export default function Upload() {
  const navigate = useNavigate();
  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [category, setCategory] = useState("");
  const [color, setColor] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitErrors, setSubmitErrors] = useState([]); // array of display strings

  const { showToast } = useToast();

  function handleFileChange(e) {
    const selected = e.target.files?.[0] ?? null;
    setFile(selected);

    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(selected ? URL.createObjectURL(selected) : null);
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setSubmitErrors([]);

    if (!file || !category) {
      setSubmitErrors(["Photo and category are required."]);
      return;
    }

    const formData = new FormData();
    formData.append("image", file);
    formData.append("category", category);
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
          <label htmlFor="upload-category">Category</label>
          <select
            id="upload-category"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            disabled={submitting}
          >
            <option value="" disabled>
              Select a category
            </option>
            {CATEGORY_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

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
    </div>
  );
}