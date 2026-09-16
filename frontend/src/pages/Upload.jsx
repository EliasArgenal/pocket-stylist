// TODO (Irineo): Upload screen.
// Should let the user pick a photo and POST it to /api/closet/items/
// (multipart/form-data) via apiClient, then show the tagging result.

import { useState } from "react";

const CATEGORY_OPTIONS = [
  { value: "TOP", label: "Top" },
  { value: "BOTTOM", label: "Bottom" },
  { value: "SHOES", label: "Shoes" },
  { value: "OUTERWEAR", label: "Outerwear" },
  { value: "ACCESSORY", label: "Accessory" },
];

export default function Upload() {
  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [category, setCategory] = useState("");
  const [color, setColor] = useState("");

  function handleFileChange(e) {
    const selected = e.target.files?.[0] ?? null;
    setFile(selected);

    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(selected ? URL.createObjectURL(selected) : null);
  }

  function handleSubmit(e) {
    // Submit intentionally not wired up yet — see TODO block above.
    e.preventDefault();
  }

  return (
    <div>
      <div className="upload-header">
        <h1>Add an Item</h1>
        <p className="upload-subtitle">
          Upload a photo and tag it manually for now — auto-tagging comes later.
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
          <label htmlFor="upload-color">Color</label>
          <input
            id="upload-color"
            type="text"
            placeholder="e.g. Navy"
            value={color}
            onChange={(e) => setColor(e.target.value)}
          />
        </div>

        <button type="submit" className="upload-submit" disabled>
          Add to Closet
        </button>
        <p className="upload-note">
          Submit is disabled until the upload endpoint is wired up.
        </p>
      </form>
    </div>
  );
}
