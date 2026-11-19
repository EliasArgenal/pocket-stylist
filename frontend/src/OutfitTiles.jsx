import { typeLabel } from "./itemTypes.js";

function capitalize(str) {
  if (!str) return "";
  return str.charAt(0).toUpperCase() + str.slice(1);
}

// One item photo + label ("Navy Jeans"). Socks show their quantity (x3).
export function OutfitItemTile({ item }) {
  const imageUrl = item.processed_image_url || item.image_url;
  const base = item.item_type ? typeLabel(item.item_type) : item.category_display;
  const label = [item.color && capitalize(item.color), base].filter(Boolean).join(" ");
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

// All the tiles for a full outfit object from the API: its items, plus the
// chosen socks (`socks_details`) when it has some and they aren't already listed.
export function OutfitTiles({ outfit }) {
  const items = outfit?.item_details ?? [];
  const socks = outfit?.socks_details;
  const showSocks = socks && !items.some((i) => i.id === socks.id);
  return (
    <div className="outfit-items">
      {items.map((item) => (
        <OutfitItemTile key={item.id} item={item} />
      ))}
      {showSocks && <OutfitItemTile item={socks} />}
    </div>
  );
}
