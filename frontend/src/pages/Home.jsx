// TODO (Irineo): Home / closet overview screen.
// Should list the user's tagged clothing items — fetch from
// /api/closet/items/ via apiClient once the backend endpoint exists.

import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import apiClient from "../api/client";
import { LoadingState, ErrorState } from "../PageStates.jsx";
import { loadErrorMessage } from "../errors.js";
import { useToast } from "../ToastContext.jsx";
import TypeSelect from "../TypeSelect.jsx";
import { typeFitsCategory, typeLabel } from "../itemTypes.js";

const CATEGORY_OPTIONS = [
  { value: "TOP", label: "Top" },
  { value: "BOTTOM", label: "Bottom" },
  { value: "SHOES", label: "Shoes" },
  { value: "OUTERWEAR", label: "Outerwear" },
  { value: "ACCESSORY", label: "Accessory" },
  { value: "SOCKS", label: "Socks" },
];

// Demo items are marked on the backend (`is_demo`), but the closet serializer
// doesn't send that field yet. The loader also stamps `notes` with
// "demo:<filename>", so fall back to that until `is_demo` is exposed.
function isDemoItem(item) {
  return item.is_demo === true || (item.notes ?? "").startsWith("demo:");
}

function capitalize(str) {
  if (!str) return "";
  return str.charAt(0).toUpperCase() + str.slice(1);
}

// Occasion tags shown as a style line, e.g. "Casual / Athletic".
const STYLE_LABELS = [
  { value: "FORMAL", label: "Fancy" },
  { value: "CASUAL", label: "Casual" },
  { value: "ATHLETIC", label: "Athletic" },
];

function styleLine(occasions) {
  if (!Array.isArray(occasions)) return "";
  return STYLE_LABELS.filter((s) => occasions.includes(s.value))
    .map((s) => s.label)
    .join(" / ");
}

function ClosetCard({ item, cardState, onStartEdit, onCancelEdit, onDraftChange, onSaveEdit, onStartDelete, onCancelDelete, onConfirmDelete }) {
  const imageUrl = item.processed_image_url || item.image_url;
  // Prefer the specific type ("Hoodie") over the broad category ("Top").
  const typeText = item.item_type ? typeLabel(item.item_type) : "";
  const title = [item.color && capitalize(item.color), typeText || item.category_display]
    .filter(Boolean)
    .join(" ");

  const editing = cardState?.editing ?? false;
  const saving = cardState?.saving ?? false;
  const saveError = cardState?.saveError ?? null;
  const confirmingDelete = cardState?.confirmingDelete ?? false;
  const deleting = cardState?.deleting ?? false;
  const deleteError = cardState?.deleteError ?? null;

  return (
    <article className="closet-card">
      <div className="closet-card-swatch">
        {imageUrl ? (
          <img
            src={imageUrl}
            alt={title || "Clothing item"}
            className="closet-card-image"
          />
        ) : (
          <span className="closet-card-image-fallback">No image</span>
        )}
        {isDemoItem(item) && <span className="closet-card-demo-badge">Demo</span>}
      </div>
      <div className="closet-card-body">
        <p className="closet-card-name">{title || "Untitled item"}</p>
        <p className="closet-card-meta">
          {item.category_display}
          {item.category === "SOCKS" && (
            <>
              <span className="dot">·</span>
              <span className="closet-card-qty">x{item.quantity ?? 1}</span>
            </>
          )}
          {item.pattern && (
            <>
              <span className="dot">·</span>
              {capitalize(item.pattern)}
            </>
          )}
        </p>
        {styleLine(item.occasions) && (
          <p className="closet-card-meta">{styleLine(item.occasions)}</p>
        )}
        {item.brand && <p className="closet-card-meta">{item.brand}</p>}
        {item.notes && !isDemoItem(item) && <p className="closet-card-notes">{item.notes}</p>}

        {editing && (
          <div className="closet-card-edit-form">
            <select
              aria-label="Category"
              value={cardState.draftCategory}
              onChange={(e) => onDraftChange("draftCategory", e.target.value)}
              disabled={saving}
            >
              {CATEGORY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <TypeSelect
              bare
              category={cardState.draftCategory}
              value={cardState.draftItemType ?? ""}
              onChange={(v) => onDraftChange("draftItemType", v)}
              disabled={saving}
              emptyLabel="No type"
            />
            {cardState.draftCategory === "SOCKS" && (
              <input
                type="number"
                min="1"
                step="1"
                inputMode="numeric"
                aria-label="Quantity"
                placeholder="Quantity"
                value={cardState.draftQuantity}
                onChange={(e) => onDraftChange("draftQuantity", e.target.value)}
                disabled={saving}
              />
            )}
            <input
              type="text"
              aria-label="Color"
              placeholder="Color"
              value={cardState.draftColor}
              onChange={(e) => onDraftChange("draftColor", e.target.value)}
              disabled={saving}
            />
            <div className="closet-card-style-picks" role="group" aria-label="Style">
              {STYLE_LABELS.map((s) => (
                <label key={s.value}>
                  <input
                    type="checkbox"
                    checked={(cardState.draftOccasions ?? []).includes(s.value)}
                    onChange={() => {
                      const current = cardState.draftOccasions ?? [];
                      onDraftChange(
                        "draftOccasions",
                        current.includes(s.value)
                          ? current.filter((v) => v !== s.value)
                          : [...current, s.value]
                      );
                    }}
                    disabled={saving}
                  />
                  {s.label}
                </label>
              ))}
            </div>
            {saveError && <p className="closet-card-field-error">{saveError}</p>}
            <div className="closet-card-edit-actions">
              <button
                type="button"
                className="closet-card-action-btn"
                onClick={onSaveEdit}
                disabled={saving}
              >
                {saving ? "Saving…" : "Save"}
              </button>
              <button
                type="button"
                className="closet-card-action-btn"
                onClick={onCancelEdit}
                disabled={saving}
              >
                Cancel
              </button>
            </div>
          </div>
        )}

        {confirmingDelete && (
          <div className="closet-card-delete-confirm" role="alertdialog" aria-label="Delete this item?">
            <p className="closet-card-delete-text">Delete this item?</p>
            <div className="closet-card-edit-actions">
              <button
                type="button"
                className="closet-card-action-btn closet-card-action-btn-danger"
                onClick={onConfirmDelete}
                disabled={deleting}
              >
                {deleting ? "Deleting…" : "Yes, delete"}
              </button>
              <button
                type="button"
                className="closet-card-action-btn"
                onClick={onCancelDelete}
                disabled={deleting}
              >
                No, keep it
              </button>
            </div>
            {deleteError && <p className="closet-card-field-error">{deleteError}</p>}
          </div>
        )}

        {!editing && !confirmingDelete && (
          <div className="closet-card-actions">
            <button type="button" className="closet-card-action-btn" onClick={onStartEdit}>
              Edit
            </button>
            <button
              type="button"
              className="closet-card-action-btn closet-card-action-btn-danger"
              onClick={onStartDelete}
            >
              Delete
            </button>
          </div>
        )}
      </div>
    </article>
  );
}

export default function Home() {
  const [items, setItems] = useState([]);
  const [status, setStatus] = useState("loading"); // "loading" | "ready" | "error"
  const [categoryFilter, setCategoryFilter] = useState(""); // "" = all
  const [typeFilter, setTypeFilter] = useState("");
  const [colorFilter, setColorFilter] = useState("");
  // Per-item UI state, keyed by item id: { editing, draftCategory,
  // draftColor, saving, saveError, confirmingDelete, deleting, deleteError }
  const [cardStates, setCardStates] = useState({});

  const { showToast } = useToast();

  // Demo closet: demoBusy is null | "loading" | "clearing".
  const [demoBusy, setDemoBusy] = useState(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [confirmingClearDemo, setConfirmingClearDemo] = useState(false);
  const [reloadKey, setReloadKey] = useState(0); // bump to re-fetch the closet
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    let cancelled = false;

    apiClient
      .get("/closet/items/")
      .then((res) => {
        if (cancelled) return;
        // DRF's PageNumberPagination wraps results as
        // { count, next, previous, results }. Fall back to a plain
        // array in case pagination ever gets turned off.
        const data = Array.isArray(res.data) ? res.data : res.data.results ?? [];
        setItems(data);
        setStatus("ready");
      })
      .catch((err) => {
        console.error("Failed to load closet items:", err);
        if (cancelled) return;
        setLoadError(loadErrorMessage(err, "your closet"));
        setStatus("error");
      });

    return () => {
      cancelled = true;
    };
  }, [reloadKey]);

  // POST /closet/items/demo/load/ adds the demo items next to the user's own
  // (running it again adds nothing). It answers { message: "Successfully
  // loaded N demo items." }, so the count is read out of the message.
  async function loadDemo() {
    setMenuOpen(false);
    setDemoBusy("loading");
    try {
      const res = await apiClient.post("/closet/items/demo/load/");
      const count = Number(/(\d+)/.exec(res.data?.message ?? "")?.[1] ?? 0);
      showToast(
        count > 0 ? `${count} demo items added` : "The demo closet is already loaded.",
        "success"
      );
      setReloadKey((n) => n + 1);
    } catch (err) {
      console.error("Failed to load demo closet:", err);
      showToast("Couldn't load the demo closet.", "error");
    } finally {
      setDemoBusy(null);
    }
  }

  // DELETE /closet/items/demo/clear/ removes only the demo items.
  async function clearDemo() {
    setDemoBusy("clearing");
    try {
      const res = await apiClient.delete("/closet/items/demo/clear/");
      const count = Number(/(\d+)/.exec(res.data?.message ?? "")?.[1] ?? 0);
      showToast(count > 0 ? `${count} demo items removed` : "There were no demo items to remove.", "success");
      setConfirmingClearDemo(false);
      setReloadKey((n) => n + 1);
    } catch (err) {
      console.error("Failed to clear demo closet:", err);
      showToast("Couldn't clear the demo items.", "error");
    } finally {
      setDemoBusy(null);
    }
  }

  function patchCardState(id, patch) {
    setCardStates((prev) => ({ ...prev, [id]: { ...prev[id], ...patch } }));
  }

  function startEdit(item) {
    patchCardState(item.id, {
      editing: true,
      draftCategory: item.category,
      draftItemType: item.item_type ?? "",
      draftColor: item.color ?? "",
      draftQuantity: String(item.quantity ?? 1),
      draftOccasions: item.occasions ?? [],
      saveError: null,
      confirmingDelete: false,
    });
  }

  function cancelEdit(id) {
    patchCardState(id, { editing: false, saveError: null });
  }

  function draftChange(id, field, value) {
    const patch = { [field]: value };
    // A type belongs to one category, so switching category clears a type
    // that no longer fits.
    if (field === "draftCategory" && !typeFitsCategory(cardStates[id]?.draftItemType, value)) {
      patch.draftItemType = "";
    }
    patchCardState(id, patch);
  }

  async function saveEdit(id) {
    const state = cardStates[id];
    if (!state) return;

    // Quantity only applies to socks. The backend field allows 0, so the
    // "whole number, at least 1" rule is checked here before sending.
    const body = {
      category: state.draftCategory,
      item_type: state.draftItemType ?? "",
      color: state.draftColor,
      occasions: state.draftOccasions ?? [],
    };
    if (state.draftCategory === "SOCKS") {
      const qty = Number(state.draftQuantity);
      if (!Number.isInteger(qty) || qty < 1) {
        patchCardState(id, { saveError: "Quantity must be a whole number of at least 1." });
        return;
      }
      body.quantity = qty;
    }

    patchCardState(id, { saving: true, saveError: null });
    try {
      const res = await apiClient.patch(`/closet/items/${id}/`, body);
      setItems((prev) => prev.map((item) => (item.id === id ? { ...item, ...res.data } : item)));
      patchCardState(id, { saving: false, editing: false });
      showToast("Item updated.", "success");
    } catch (err) {
      console.error("Failed to update closet item:", err);
      const detail =
        err.response?.data &&
        Object.values(err.response.data)
          .flat()
          .join(" ");
      patchCardState(id, { saving: false, saveError: detail || "Couldn't save those changes." });
      showToast("Couldn't update item.", "error");
    }
  }

  function startDelete(id) {
    patchCardState(id, { confirmingDelete: true, deleteError: null, editing: false });
  }

  function cancelDelete(id) {
    patchCardState(id, { confirmingDelete: false });
  }

  // Removes the card from the screen right away, then calls DELETE (the
  // backend soft-deletes, so the photo and details survive for about a
  // minute). The toast offers Undo for 8 seconds; if it's ignored the
  // removal just stays.
  async function confirmDelete(id) {
    const index = items.findIndex((item) => item.id === id);
    const removedItem = items[index];
    if (!removedItem) return;

    setItems((prev) => prev.filter((item) => item.id !== id));
    setCardStates((prev) => {
      const next = { ...prev };
      delete next[id];
      return next;
    });

    try {
      await apiClient.delete(`/closet/items/${id}/`);
      showToast("Item deleted.", "success", {
        actionLabel: "Undo",
        onAction: () => undoDelete(removedItem, index),
      });
    } catch (err) {
      console.error("Failed to delete closet item:", err);
      // Put it back where it was, still showing the delete prompt + error.
      reinsertItem(removedItem, index);
      patchCardState(id, { confirmingDelete: true, deleting: false, deleteError: "Couldn't delete this item." });
      showToast("Couldn't delete item.", "error");
    }
  }

  // Puts an item back at (about) its old position in the list.
  function reinsertItem(item, index) {
    setItems((prev) => {
      if (prev.some((p) => p.id === item.id)) return prev;
      const next = [...prev];
      next.splice(Math.min(index, next.length), 0, item);
      return next;
    });
  }

  // POST /closet/items/<id>/restore/ -> 200 with the full item. After the
  // backend's 1-minute window it answers 400 (or 404 once purged).
  async function undoDelete(item, index) {
    try {
      const res = await apiClient.post(`/closet/items/${item.id}/restore/`);
      reinsertItem({ ...item, ...res.data }, index);
      showToast("Item restored.", "success");
    } catch (err) {
      console.error("Failed to restore closet item:", err);
      const status = err.response?.status;
      if (status === 400 || status === 404) {
        showToast("Too late, permanently deleted.", "error");
      } else {
        showToast("Couldn't undo. Try again in a moment.", "error");
      }
    }
  }

  // Distinct categories actually present in the closet, in first-seen
  // order — [value, display label] pairs, sourced straight from
  // whatever the server tagged each item with.
  const categoryOptions = useMemo(() => {
    const seen = new Map();
    items.forEach((item) => {
      if (item.category && !seen.has(item.category)) {
        seen.set(item.category, item.category_display ?? item.category);
      }
    });
    return Array.from(seen.entries());
  }, [items]);

  // Types actually present in the closet (narrowed to the chosen category).
  const typeOptions = useMemo(() => {
    const seen = new Set();
    items.forEach((item) => {
      if (item.item_type && (!categoryFilter || item.category === categoryFilter)) {
        seen.add(item.item_type);
      }
    });
    return Array.from(seen).map((value) => [value, typeLabel(value)]);
  }, [items, categoryFilter]);

  const filteredItems = useMemo(() => {
    const colorQuery = colorFilter.trim().toLowerCase();
    return items.filter((item) => {
      const matchesCategory = !categoryFilter || item.category === categoryFilter;
      const matchesType = !typeFilter || item.item_type === typeFilter;
      const matchesColor = !colorQuery || (item.color ?? "").toLowerCase().includes(colorQuery);
      return matchesCategory && matchesType && matchesColor;
    });
  }, [items, categoryFilter, typeFilter, colorFilter]);

  const hasActiveFilters = categoryFilter !== "" || typeFilter !== "" || colorFilter.trim() !== "";

  function clearFilters() {
    setCategoryFilter("");
    setTypeFilter("");
    setColorFilter("");
  }

  const hasDemoItems = items.some(isDemoItem);

  return (
    <div>
      <div className="closet-header">
        <h1>Your Closet</h1>
        <span className="closet-count">
          {status === "ready"
            ? hasActiveFilters
              ? `${filteredItems.length} of ${items.length} items`
              : `${items.length} items`
            : ""}
        </span>
        {status === "ready" && (
          <div className="demo-menu">
            <button
              type="button"
              className="upload-secondary-btn"
              onClick={() => setMenuOpen((o) => !o)}
              aria-expanded={menuOpen}
              aria-haspopup="menu"
              disabled={demoBusy !== null}
            >
              Demo ▾
            </button>
            {menuOpen && (
              <div className="demo-menu-popover" role="menu">
                <button type="button" role="menuitem" onClick={loadDemo}>
                  Load demo closet
                </button>
                <button
                  type="button"
                  role="menuitem"
                  disabled={!hasDemoItems}
                  title={hasDemoItems ? undefined : "No demo items in your closet"}
                  onClick={() => {
                    setMenuOpen(false);
                    setConfirmingClearDemo(true);
                  }}
                >
                  Clear demo
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {demoBusy && (
        <div className="upload-progress" role="status" aria-live="polite">
          <span className="upload-spinner" aria-hidden="true" />
          <span>
            {demoBusy === "loading"
              ? "Adding the demo closet — this can take a few seconds…"
              : "Removing the demo items…"}
          </span>
        </div>
      )}

      {confirmingClearDemo && (
        <div className="outfit-removal-confirm" role="alertdialog" aria-label="Clear the demo items?">
          <p className="outfit-removal-text">
            Remove all demo items? Items you uploaded yourself are not touched.
          </p>
          <div className="outfit-removal-actions">
            <button
              type="button"
              className="outfit-removal-btn outfit-removal-btn-confirm"
              onClick={clearDemo}
              disabled={demoBusy !== null}
            >
              {demoBusy === "clearing" ? "Removing…" : "Yes, remove demo items"}
            </button>
            <button
              type="button"
              className="outfit-removal-btn"
              onClick={() => setConfirmingClearDemo(false)}
              disabled={demoBusy !== null}
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {status === "ready" && items.length > 0 && (
        <div className="closet-filters">
          <div className="closet-filter-field">
            <label htmlFor="closet-filter-category">Category</label>
            <select
              id="closet-filter-category"
              value={categoryFilter}
              onChange={(e) => {
                setCategoryFilter(e.target.value);
                setTypeFilter(""); // the type list changes with the category
              }}
            >
              <option value="">All categories</option>
              {categoryOptions.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </div>

          {typeOptions.length > 0 && (
            <div className="closet-filter-field">
              <label htmlFor="closet-filter-type">Type</label>
              <select
                id="closet-filter-type"
                value={typeFilter}
                onChange={(e) => setTypeFilter(e.target.value)}
              >
                <option value="">All types</option>
                {typeOptions.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="closet-filter-field">
            <label htmlFor="closet-filter-color">Color</label>
            <input
              id="closet-filter-color"
              type="text"
              placeholder="e.g. navy"
              value={colorFilter}
              onChange={(e) => setColorFilter(e.target.value)}
            />
          </div>

          {hasActiveFilters && (
            <button type="button" className="closet-filter-clear" onClick={clearFilters}>
              Clear filters
            </button>
          )}
        </div>
      )}

      {status === "loading" && <LoadingState message="Loading your closet…" />}

      {status === "error" && (
        <ErrorState
          message={loadError}
          onRetry={() => {
            setStatus("loading");
            setReloadKey((n) => n + 1);
          }}
        />
      )}

      {status === "ready" && items.length === 0 && (
        <div className="closet-empty">
          <p className="closet-empty-title">Your closet is empty</p>
          <p className="closet-empty-text">
            Add your first piece and we'll take care of background removal
            and tagging for you.
          </p>
          <Link to="/upload" className="closet-empty-cta">
            Upload your first item
          </Link>
          <p className="closet-empty-text">or try the app with sample clothes:</p>
          <button
            type="button"
            className="upload-secondary-btn"
            onClick={loadDemo}
            disabled={demoBusy !== null}
          >
            {demoBusy === "loading" ? "Loading demo closet…" : "Load demo closet"}
          </button>
        </div>
      )}

      {status === "ready" && items.length > 0 && filteredItems.length === 0 && (
        <div className="closet-empty">
          <p className="closet-empty-title">No items match your filters</p>
          <p className="closet-empty-text">
            Try a different category, type or color, or clear your filters.
          </p>
          <button
            type="button"
            className="closet-empty-cta closet-empty-cta-button"
            onClick={clearFilters}
          >
            Clear filters
          </button>
        </div>
      )}

      {status === "ready" && filteredItems.length > 0 && (
        <div className="closet-grid">
          {filteredItems.map((item) => (
            <ClosetCard
              key={item.id}
              item={item}
              cardState={cardStates[item.id]}
              onStartEdit={() => startEdit(item)}
              onCancelEdit={() => cancelEdit(item.id)}
              onDraftChange={(field, value) => draftChange(item.id, field, value)}
              onSaveEdit={() => saveEdit(item.id)}
              onStartDelete={() => startDelete(item.id)}
              onCancelDelete={() => cancelDelete(item.id)}
              onConfirmDelete={() => confirmDelete(item.id)}
            />
          ))}
        </div>
      )}
    </div>
  );
}
