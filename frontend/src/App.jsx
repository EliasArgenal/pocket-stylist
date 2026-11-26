import { Routes, Route, Link } from "react-router-dom";
import Home from "./pages/Home.jsx";
import Upload from "./pages/Upload.jsx";
import Outfit from "./pages/Outfit.jsx";
import SavedOutfits from "./pages/SavedOutfits.jsx";
import BestNextBuy from "./pages/BestNextBuy.jsx";
import WearHistory from "./pages/WearHistory.jsx";
import Collections from "./pages/Collections.jsx";
import CollectionTrip from "./pages/CollectionTrip.jsx";
import ErrorBoundary from "./ErrorBoundary.jsx";

export default function App() {
  return (
    <>
      <nav>
        <Link to="/">Home</Link>
        <Link to="/upload">Upload</Link>
        <Link to="/outfit">Create Outfit</Link>
        <Link to="/saved-outfits">Saved Outfits</Link>
        <Link to="/wear-history">Wear History</Link>
        <Link to="/collections">Collections</Link>
        <Link to="/best-next-buy">Best Next Buy</Link>
      </nav>
      <main>
        <ErrorBoundary>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/upload" element={<Upload />} />
          <Route path="/outfit" element={<Outfit />} />
          <Route path="/saved-outfits" element={<SavedOutfits />} />
          <Route path="/wear-history" element={<WearHistory />} />
          <Route path="/collections" element={<Collections />} />
          <Route path="/collections/:id" element={<CollectionTrip />} />
          <Route path="/best-next-buy" element={<BestNextBuy />} />
        </Routes>
        </ErrorBoundary>
      </main>
    </>
  );
}