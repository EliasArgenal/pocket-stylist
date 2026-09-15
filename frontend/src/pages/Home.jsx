// TODO (Irineo): Home / closet overview screen.
// Should list the user's tagged clothing items — fetch from
// /api/closet/items/ via apiClient once the backend endpoint exists.

const MOCK_ITEMS = [
  {
    id: 1,
    name: "Wool Blazer",
    category: "Outerwear",
    color: "Navy",
    colorHex: "#1f2a44",
    pattern: "solid",
    brand: "Uniqlo",
    notes: "Dry clean only",
  },
  {
    id: 2,
    name: "Silk Blouse",
    category: "Tops",
    color: "Ivory",
    colorHex: "#f1e9dd",
    pattern: "solid",
    brand: "Everlane",
    notes: "Runs small, size up",
  },
  {
    id: 3,
    name: "Pleated Trousers",
    category: "Bottoms",
    color: "Charcoal",
    colorHex: "#35322c",
    pattern: "solid",
    brand: "COS",
    notes: "High waist",
  },
  {
    id: 4,
    name: "Corduroy Jacket",
    category: "Outerwear",
    color: "Rust",
    colorHex: "#b5541c",
    pattern: "solid",
    brand: "Madewell",
    notes: "Warm, casual only",
  },
  {
    id: 5,
    name: "Striped Tee",
    category: "Tops",
    color: "Sage",
    colorHex: "#7c8b6f",
    pattern: "striped",
    brand: "Uniqlo",
    notes: "Everyday wear",
  },
  {
    id: 6,
    name: "Wrap Skirt",
    category: "Bottoms",
    color: "Camel",
    colorHex: "#c29b62",
    pattern: "solid",
    brand: "Reformation",
    notes: "Pairs well with boots",
  },
  {
    id: 7,
    name: "Plaid Scarf",
    category: "Accessories",
    color: "Black / Red",
    colorHex: "#22223b",
    pattern: "plaid",
    brand: "—",
    notes: "Indoor + outdoor",
  },
  {
    id: 8,
    name: "Cable Knit Sweater",
    category: "Tops",
    color: "Cream",
    colorHex: "#efe7dc",
    pattern: "solid",
    brand: "Aritzia",
    notes: "Cozy, oversized fit",
  },
];

function swatchStyle(item) {
  const { colorHex, pattern } = item;

  if (pattern === "striped") {
    return {
      background: `repeating-linear-gradient(45deg, ${colorHex}, ${colorHex} 10px, ${colorHex}cc 10px, ${colorHex}cc 20px)`,
    };
  }

  if (pattern === "plaid") {
    return {
      backgroundColor: colorHex,
      backgroundImage: `repeating-linear-gradient(0deg, rgba(255,255,255,0.12) 0 2px, transparent 2px 18px),
        repeating-linear-gradient(90deg, rgba(255,255,255,0.12) 0 2px, transparent 2px 18px)`,
    };
  }

  return { backgroundColor: colorHex };
}

function ClosetCard({ item }) {
  return (
    <article className="closet-card">
      <div className="closet-card-swatch" style={swatchStyle(item)} />
      <div className="closet-card-body">
        <p className="closet-card-name">{item.name}</p>
        <p className="closet-card-meta">
          {item.category}
          <span className="dot">·</span>
          {item.color}
        </p>
        <p className="closet-card-meta">{item.brand}</p>
        {item.notes && <p className="closet-card-notes">{item.notes}</p>}
      </div>
    </article>
  );
}



export default function Home() {
  const items = MOCK_ITEMS;
  
  return (
    <div>
      <div className="closet-header">
        <h1>Your Closet</h1>
        <span className="closet-count">{items.length} items</span>
      </div>

      {items.length === 0 ? (
        <div className="closet-empty">
          <p>No items yet. Upload your first piece to get started.</p>
        </div>
      ) : (
        <div className="closet-grid">
          {items.map((item) => (
            <ClosetCard key={item.id} item={item} />
          ))}
        </div>
      )}
    </div>
  );
}
