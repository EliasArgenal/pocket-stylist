// TODO (Irineo): Outfit screen.
// Should call /api/outfits/suggest/ via apiClient and let the user
// browse/save a suggested outfit.

const OCCASION_LABELS = {
  CASUAL: "Casual",
  WORK: "Work",
  FORMAL: "Formal",
};

const MOCK_OUTFITS = [
  {
    id: 1,
    occasion: "WORK",
    weather_context: "62°F, partly cloudy",
    items: [
      { id: 1, category: "Outerwear", color: "Navy", colorHex: "#1f2a44" },
      { id: 2, category: "Tops", color: "Ivory", colorHex: "#f1e9dd" },
      { id: 3, category: "Bottoms", color: "Charcoal", colorHex: "#35322c" },
    ],
  },
  {
    id: 2,
    occasion: "CASUAL",
    weather_context: "75°F, sunny",
    items: [
      { id: 4, category: "Tops", color: "Sage", colorHex: "#7c8b6f" },
      { id: 5, category: "Bottoms", color: "Camel", colorHex: "#c29b62" },
      { id: 6, category: "Shoes", color: "White", colorHex: "#eae7e0" },
    ],
  },
  {
    id: 3,
    occasion: "FORMAL",
    weather_context: "55°F, clear",
    items: [
      { id: 7, category: "Outerwear", color: "Black", colorHex: "#22223b" },
      { id: 8, category: "Tops", color: "White", colorHex: "#f4f2ee" },
      { id: 9, category: "Bottoms", color: "Charcoal", colorHex: "#35322c" },
      { id: 10, category: "Accessory", color: "Black", colorHex: "#1a1a24" },
    ],
  },
];

function OutfitItemSwatch({ item }) {
  return (
    <div className="outfit-item">
      <div className="outfit-item-swatch" style={{ backgroundColor: item.colorHex }} />
      <p className="outfit-item-label">
        {item.color} {item.category}
      </p>
    </div>
  );
}

function OutfitCard({ outfit }) {
  return (
    <article className="outfit-card">
      <div className="outfit-card-header">
        <span className="outfit-badge">{OCCASION_LABELS[outfit.occasion] ?? outfit.occasion}</span>
        <span className="outfit-weather">{outfit.weather_context}</span>
      </div>

      <div className="outfit-items">
        {outfit.items.map((item) => (
          <OutfitItemSwatch key={item.id} item={item} />
        ))}
      </div>

      <div className="outfit-card-footer">
        <button type="button" className="outfit-feedback-btn" disabled aria-label="Thumbs up">
          👍
        </button>
        <button type="button" className="outfit-feedback-btn" disabled aria-label="Thumbs down">
          👎
        </button>
      </div>
    </article>
  );
}

export default function Outfit() {
  const outfits = MOCK_OUTFITS;

  return (
    <div>
      <div className="outfit-header">
        <h1>Suggested Outfits</h1>
        <p className="outfit-subtitle">
          Suggestions are static for now — live results will show up here
          once Elias's matching endpoint is ready.
        </p>
      </div>

      {outfits.length === 0 ? (
        <div className="closet-empty">
          <p>No suggestions yet.</p>
        </div>
      ) : (
        <div className="outfit-list">
          {outfits.map((outfit) => (
            <OutfitCard key={outfit.id} outfit={outfit} />
          ))}
        </div>
      )}
    </div>
  );
}
