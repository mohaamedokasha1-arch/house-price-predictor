/**
 * App.tsx
 * =======
 * Root component: browser router, top navigation and the two routes.
 *
 *   /        -> HomePage   (hero + prediction form)
 *   /result  -> ResultPage (prediction result; state passed via router)
 */

import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import { apiUrl } from "./api/predictionClient";
import HomePage from "./pages/HomePage";
import ResultPage from "./pages/ResultPage";

export default function App() {
  return (
    <BrowserRouter>
      <div className="app-shell">
        <header className="topbar">
          <Link to="/" className="brand">
            🏠 House Price <span className="brand-accent">Predictor</span>
          </Link>
          <nav className="topnav">
            <Link to="/">Predict</Link>
            <a href={apiUrl("/docs")} target="_blank" rel="noreferrer">
              API docs
            </a>
          </nav>
        </header>

        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/result" element={<ResultPage />} />
          <Route path="*" element={<HomePage />} />
        </Routes>

        <footer className="footer">
          House Price Predictor · Phase 2–5 project · FastAPI + React + scikit-learn
        </footer>
      </div>
    </BrowserRouter>
  );
}
