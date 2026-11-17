import { typesForCategory, typeLabel } from "./itemTypes.js";

// "Type" dropdown (Hoodie, Jeans, Sneakers...) filtered by the chosen category.
//   - no category chosen  -> disabled, with a hint (types depend on the category)
//   - category with no types (Accessory) -> renders nothing
//   - `value` that isn't in the category's list (e.g. the auto-tagger guessed
//     a type that doesn't match the category) is kept as an extra option so
//     it is never silently dropped.
// `bare` renders just the <select> (for the compact Home edit form).
export default function TypeSelect({
  id,
  category,
  value,
  onChange,
  disabled = false,
  emptyLabel = "Auto-detect",
  label = "Type (optional)",
  bare = false,
}) {
  const options = typesForCategory(category);
  if (category && options.length === 0) return null;

  const needsExtra = value && !options.some((o) => o.value === value);

  const select = (
    <select
      id={id}
      aria-label={bare ? "Type" : undefined}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      disabled={disabled || !category}
    >
      <option value="">{emptyLabel}</option>
      {needsExtra && <option value={value}>{typeLabel(value)}</option>}
      {options.map((opt) => (
        <option key={opt.value} value={opt.value}>
          {opt.label}
        </option>
      ))}
    </select>
  );

  if (bare) return select;

  return (
    <div className="upload-field">
      <label htmlFor={id}>{label}</label>
      {select}
      {!category && <p className="upload-filename">Pick a category first to choose a type.</p>}
    </div>
  );
}
