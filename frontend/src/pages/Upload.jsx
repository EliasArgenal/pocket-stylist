// TODO (Irineo): Upload screen.
// Should let the user pick a photo and POST it to /api/closet/items/
// (multipart/form-data) via apiClient, then show the tagging result.

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import apiClient from "../api/client";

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
  const [submitError, setSubmitError] = useState(null);

  function handleFileChange(e) {
    const selected = e.target.files?.[0] ?? null;
    setFile(selected);

    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(selected ? URL.createObjectURL(selected) : null);
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setSubmitError(null);

    if (!file || !category) {
      setSubmitError("Photo and category are required.");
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
      navigate("/");
    } catch (err) {
      console.error("Failed to add closet item:", err);
      setSubmitError(
        err.response?.status === 401
          ? "Not authenticated — set VITE_API_TOKEN in your .env (see src/api/client.js)."
          : "Something went wrong adding this item. Check the console for details."
      );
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

        {submitError && <p className="upload-note upload-note-error">{submitError}</p>}
      </form>
    </div>
  );
}
