import { Routes, Route, Link } from "react-router-dom";
import Home from "./pages/Home.jsx";
import Upload from "./pages/Upload.jsx";
import Outfit from "./pages/Outfit.jsx";
import SavedOutfits from "./pages/SavedOutfits.jsx";

export default function App() {
  return (
    <>
      <nav>
        <Link to="/">Home</Link>
        <Link to="/upload">Upload</Link>
        <Link to="/outfit">Create Outfit</Link>
        <Link to="/saved-outfits">Saved Outfits</Link>
      </nav>
      <main>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/upload" element={<Upload />} />
          <Route path="/outfit" element={<Outfit />} />
          <Route path="/saved-outfits" element={<SavedOutfits />} />
        </Routes>
      </main>
    </>
  );
}