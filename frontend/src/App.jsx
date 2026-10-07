import { Routes, Route, Link } from "react-router-dom";
import Home from "./pages/Home.jsx";
import Upload from "./pages/Upload.jsx";
import Outfit from "./pages/Outfit.jsx";

export default function App() {
  return (
    <>
      <nav>
        <Link to="/">Home</Link>
        <Link to="/upload">Upload</Link>
        <Link to="/outfit">Create Outfit</Link>
      </nav>
      <main>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/upload" element={<Upload />} />
          <Route path="/outfit" element={<Outfit />} />
        </Routes>
      </main>
    </>
  );
}
