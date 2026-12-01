// TODO (Irineo): Upload screen.
// Should let the user pick a photo and POST it to /api/closet/items/
// (multipart/form-data) via apiClient, then show the tagging result.

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import apiClient from "../api/client";
import { useToast } from "../ToastContext.jsx";
import TypeSelect from "../TypeSelect.jsx";
import { typeFitsCategory } from "../itemTypes.js";
import { actionErrorMessage } from "../errors.js";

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

const LINK_FAIL_NOTE = "Couldn't read this link — enter details manually.";

// "Add from link": paste a product URL -> POST /closet/items/from_link/ (the
// backend scrapes the page, cuts out the background and guesses the tags, but
// does NOT save anything) -> confirm step where every field is editable ->
// Save goes through the normal create endpoint (POST /closet/items/).
//
// steps: "input" -> "loading" -> "confirm"
// When the link can't be read, "confirm" is shown with no photo and a note,
// so the user picks a photo themselves and fills the details in by hand.
function LinkUpload() {
  const navigate = useNavigate();
  const { showToast } = useToast();

  const [step, setStep] = useState("input");
  const [url, setUrl] = useState("");
  const [linkError, setLinkError] = useState("");
  const [note, setNote] = useState(""); // shown on the confirm step when the link failed

  // Confirm-step fields.
  const [imageData, setImageData] = useState(null); // data: URL from the backend, or null
  const [manualFile, setManualFile] = useState(null); // used only when there's no imageData
  const [manualPreview, setManualPreview] = useState(null);
  const [category, setCategory] = useState("");
  const [itemType, setItemType] = useState("");
  const [color, setColor] = useState("");
  const [brand, setBrand] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [saving, setSaving] = useState(false);
  const [saveErrors, setSaveErrors] = useState([]);

  const isSocks = category === "SOCKS";

  function reset() {
    if (manualPreview) URL.revokeObjectURL(manualPreview);
    setStep("input");
    setUrl("");
    setLinkError("");
    setNote("");
    setImageData(null);
    setManualFile(null);
    setManualPreview(null);
    setCategory("");
    setItemType("");
    setColor("");
    setBrand("");
    setQuantity("1");
    setSaveErrors([]);
  }

  async function handleRead(e) {
    e.preventDefault();
    const trimmed = url.trim();
    if (!/^https?:\/\/\S+$/i.test(trimmed)) {
      setLinkError("Paste a full product link starting with http:// or https://");
      return;
    }
    setLinkError("");
    setStep("loading");

    let prefill = null;
    let ok = false;
    try {
      const res = await apiClient.post("/closet/items/from_link/", { url: trimmed });
      prefill = res.data?.prefill ?? null;
      ok = res.data?.success === true && !!prefill?.image_base64;
    } catch (err) {
      console.error("from_link failed:", err);
    }

    // Pre-fill whatever came back, even on a partial failure (the site's
    // color/brand are still useful). The category only counts if it is one
    // of the real enum values.
    const cat = (prefill?.category || "").toUpperCase();
    const validCat = CATEGORY_OPTIONS.some((o) => o.value === cat) ? cat : "";
    setCategory(validCat);
    // The backend's from_link may include its guessed item_type; use it only
    // if it fits the category.
    const guessedType = (prefill?.item_type || "").toUpperCase();
    setItemType(typeFitsCategory(guessedType, validCat) ? guessedType : "");
    setColor(prefill?.color ? String(prefill.color) : "");
    setBrand(prefill?.brand ? String(prefill.brand) : "");
    setImageData(ok ? prefill.image_base64 : null);
    setNote(ok ? "" : LINK_FAIL_NOTE);
    setStep("confirm");
  }

  function handleManualFile(e) {
    const selected = e.target.files?.[0] ?? null;
    setManualFile(selected);
    if (manualPreview) URL.revokeObjectURL(manualPreview);
    setManualPreview(selected ? URL.createObjectURL(selected) : null);
  }

  async function handleSave(e) {
    e.preventDefault();
    setSaveErrors([]);

    if (!imageData && !manualFile) {
      setSaveErrors(["Please choose a photo."]);
      return;
    }

    let quantityValue = 1;
    if (isSocks) {
      quantityValue = Number(quantity);
      if (!Number.isInteger(quantityValue) || quantityValue < 1) {
        setSaveErrors(["Quantity must be a whole number of at least 1."]);
        return;
      }
    }

    setSaving(true);
    try {
      // The cleaned photo arrives as a base64 data URL; turn it back into a
      // real file so the normal multipart create endpoint can take it.
      let imageFile = manualFile;
      if (imageData) {
        const blob = await (await fetch(imageData)).blob();
        imageFile = new File([blob], "from-link.png", { type: blob.type || "image/png" });
      }

      const formData = new FormData();
      formData.append("image", imageFile);
      // Blank category/color are simply left out -- the backend auto-detects them.
      if (category) formData.append("category", category);
      if (itemType) formData.append("item_type", itemType);
      if (color.trim()) formData.append("color", color.trim());
      if (brand.trim()) formData.append("brand", brand.trim());
      if (isSocks) formData.append("quantity", String(quantityValue));

      await apiClient.post("/closet/items/", formData);
      showToast("Item added to your closet.", "success");
      navigate("/");
    } catch (err) {
      console.error("Failed to save item from link:", err);
      if (err.response?.status === 401) {
        setSaveErrors(["Not authenticated — set VITE_API_TOKEN in your .env (see src/api/client.js)."]);
      } else if (err.response?.status === 400) {
        const messages = extractFieldErrors(err.response.data);
        setSaveErrors(messages.length > 0 ? messages : ["Something went wrong adding this item."]);
      } else {
        setSaveErrors([actionErrorMessage(err, "adding this item")]);
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="upload-form upload-link">
      <div className="upload-header">
        <h2>Add from link</h2>
        <p className="upload-subtitle">
          Paste a product link and we'll pull in the photo and details. You can fix
          anything before saving.
        </p>
      </div>

      {(step === "input" || step === "loading") && (
        <form onSubmit={handleRead} className="upload-link-form">
          <div className="upload-field">
            <label htmlFor="upload-link-url">Product link</label>
            <div className="upload-link-row">
              <input
                id="upload-link-url"
                type="text"
                inputMode="url"
                placeholder="https://store.com/products/blue-shirt"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                disabled={step === "loading"}
              />
              <button
                type="submit"
                className="upload-submit"
                disabled={step === "loading" || !url.trim()}
              >
                {step === "loading" ? "Reading…" : "Read link"}
              </button>
            </div>
          </div>

          {linkError && <p className="upload-note upload-note-error">{linkError}</p>}

          {step === "loading" && (
            <div className="upload-progress" role="status" aria-live="polite">
              <span className="upload-spinner" aria-hidden="true" />
              <span>Reading the link and cleaning up the photo — this can take several seconds…</span>
            </div>
          )}
        </form>
      )}

      {step === "confirm" && (
        <form onSubmit={handleSave} className="upload-link-form">
          {note && <p className="upload-note upload-note-error" role="status">{note}</p>}

          <div className="upload-field">
            <label htmlFor="upload-link-photo">Photo</label>
            <div className="upload-dropzone">
              {imageData || manualPreview ? (
                <img
                  src={imageData || manualPreview}
                  alt="Item preview"
                  className="upload-preview"
                />
              ) : (
                <span className="upload-dropzone-hint">No photo yet</span>
              )}
              {!imageData && (
                <input
                  id="upload-link-photo"
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  onChange={handleManualFile}
                  disabled={saving}
                />
              )}
            </div>
          </div>

          <div className="upload-field">
            <label htmlFor="upload-link-category">Category</label>
            <select
              id="upload-link-category"
              value={category}
              onChange={(e) => {
                setCategory(e.target.value);
                if (!typeFitsCategory(itemType, e.target.value)) setItemType("");
              }}
              disabled={saving}
            >
              <option value="">Auto-detect</option>
              {CATEGORY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <TypeSelect
            id="upload-link-type"
            category={category}
            value={itemType}
            onChange={setItemType}
            disabled={saving}
          />

          <div className="upload-field">
            <label htmlFor="upload-link-color">Color</label>
            <input
              id="upload-link-color"
              type="text"
              placeholder="e.g. Navy — leave blank to auto-detect"
              value={color}
              onChange={(e) => setColor(e.target.value)}
              disabled={saving}
            />
          </div>

          <div className="upload-field">
            <label htmlFor="upload-link-brand">Brand (optional)</label>
            <input
              id="upload-link-brand"
              type="text"
              value={brand}
              onChange={(e) => setBrand(e.target.value)}
              disabled={saving}
            />
          </div>

          {isSocks && (
            <div className="upload-field">
              <label htmlFor="upload-link-quantity">Quantity</label>
              <div className="upload-qty">
                <input
                  id="upload-link-quantity"
                  type="number"
                  min="1"
                  step="1"
                  inputMode="numeric"
                  value={quantity}
                  onChange={(e) => setQuantity(e.target.value)}
                  disabled={saving}
                />
              </div>
            </div>
          )}

          <div className="upload-link-actions">
            <button type="submit" className="upload-submit" disabled={saving}>
              {saving ? "Saving…" : "Save to Closet"}
            </button>
            <button type="button" className="upload-secondary-btn" onClick={reset} disabled={saving}>
              Start over
            </button>
          </div>

          {saving && (
            <div className="upload-progress" role="status" aria-live="polite">
              <span className="upload-spinner" aria-hidden="true" />
              <span>Saving to your closet…</span>
            </div>
          )}

          {saveErrors.length > 0 && (
            <ul className="upload-error-list" role="alert">
              {saveErrors.map((msg, i) => (
                <li key={i} className="upload-note upload-note-error">
                  {msg}
                </li>
              ))}
            </ul>
          )}
        </form>
      )}
    </section>
  );
}

const MAX_BATCH = 10;

// Batch import: pick up to 10 photos, they upload one at a time (so the
// auto-tagger never gets swamped) and each gets its own result line.
// Color is always auto-detected. Category and type are auto-detected too
// unless you pick them here, in which case they apply to every photo in the
// batch (handy for e.g. a batch of hoodies).
function BatchUpload() {
  const { showToast } = useToast();
  const [files, setFiles] = useState([]);
  const [category, setCategory] = useState("");
  const [itemType, setItemType] = useState("");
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
      if (category) formData.append("category", category);
      if (itemType) formData.append("item_type", itemType);
      try {
        await apiClient.post("/closet/items/", formData);
        ok += 1;
        setResult(i, { state: "done" });
      } catch (err) {
        console.error("Batch upload failed for", files[i].name, err);
        let message = actionErrorMessage(err, `uploading ${files[i].name}`);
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
          Category, type and color are detected automatically — or pick a category
          and type below to apply to every photo in the batch.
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

      <div className="upload-field">
        <label htmlFor="upload-batch-category">Category for all (optional)</label>
        <select
          id="upload-batch-category"
          value={category}
          onChange={(e) => {
            setCategory(e.target.value);
            if (!typeFitsCategory(itemType, e.target.value)) setItemType("");
          }}
          disabled={running}
        >
          <option value="">Auto-detect</option>
          {CATEGORY_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </div>

      <TypeSelect
        id="upload-batch-type"
        category={category}
        value={itemType}
        onChange={setItemType}
        disabled={running}
        label="Type for all (optional)"
      />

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
  const [itemType, setItemType] = useState("");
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
    // Type is optional too: left on "Auto-detect", the tagger guesses it and
    // you can change it afterwards from the closet card's Edit button.
    if (itemType) formData.append("item_type", itemType);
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
        setSubmitErrors([actionErrorMessage(err, "adding this item")]);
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
            onChange={(e) => {
              setCategory(e.target.value);
              if (!typeFitsCategory(itemType, e.target.value)) setItemType("");
            }}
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

        <TypeSelect
          id="upload-type"
          category={category}
          value={itemType}
          onChange={setItemType}
          disabled={submitting}
        />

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

      <LinkUpload />

      <BatchUpload />
    </div>
  );
}