import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Routes, Route, Link, NavLink, useLocation } from "react-router-dom";
import CommandPalette from "./components/CommandPalette";
import HomePage from "./pages/HomePage";

import LoadingHint from "./components/LoadingHint";
import { ChartNoAxesCombined, Building2, Compass, Search } from "lucide-react";

const ListingPage = lazy(() => import("./pages/ListingPage"));
const CompanyPage = lazy(() => import("./pages/CompanyPage"));
const RevenueCoveragePage = lazy(() => import("./pages/RevenueCoveragePage"));
const CompanyInformationCoveragePage = lazy(() => import("./pages/CompanyInformationCoveragePage"));
const ResearchPage = lazy(() => import("./pages/ResearchPage"));

export default function App() {
  const [paletteOpen, setPaletteOpen] = useState(false);
  const searchTrigger = useRef<HTMLElement | null>(null);
  const {pathname} = useLocation();
  useEffect(() => {window.scrollTo(0, 0);}, [pathname]);

  function openSearch(trigger?: HTMLElement) {
    searchTrigger.current = trigger ?? (document.activeElement instanceof HTMLElement ? document.activeElement : null);
    setPaletteOpen(true);
  }

  function closeSearch() {
    const trigger = searchTrigger.current;
    setPaletteOpen(false);
    requestAnimationFrame(() => { if (trigger?.isConnected) trigger.focus(); });
  }

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (paletteOpen) closeSearch();
        else openSearch();
      }
      if (e.key === "/" && !paletteOpen && document.activeElement === document.body) {
        e.preventDefault();
        openSearch();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [paletteOpen]);

  return (
    <>
      <div className="min-h-full flex flex-col">
        <header className="site-header">
          <div>
            <Link to="/" className="wordmark">
              <svg viewBox="0 0 32 32" width="31" height="31" fill="currentColor" aria-hidden="true">
                <path d="M1 24 9 8h6L7 24z" opacity=".5"/><path d="M9 28 21 4h6L15 28z"/><path d="m19 24 6-12h6l-6 12z" opacity=".75"/>
              </svg>
              <span>Product<span>Intel</span></span>
            </Link>
            <nav aria-label="Main">
              <NavLink to="/" end aria-label="Explore" title="Explore"><Compass size={17}/><span>Explore</span></NavLink>
              <NavLink to="/company-information" aria-label="Companies" title="Companies"><Building2 size={17}/><span>Companies</span></NavLink>
              <NavLink to="/revenue-coverage" aria-label="Coverage" title="Revenue coverage"><ChartNoAxesCombined size={17}/><span>Revenue</span></NavLink>
            </nav>
            <button onClick={event => openSearch(event.currentTarget)} aria-label="Search companies and products"
              aria-haspopup="dialog" title="Search companies and products">
              <Search size={17}/><span>Search</span><kbd className="kbd">⌘ K</kbd>
            </button>
          </div>
        </header>

        <main className="flex-1">
          <Suspense fallback={<div className="py-16" role="status"><LoadingHint label="Opening workspace…" /></div>}>
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/listing/:ticker" element={<ListingPage />} />
            <Route path="/company/:ticker" element={<CompanyPage />} />
            <Route path="/revenue-coverage" element={<RevenueCoveragePage />} />
            <Route path="/company-information" element={<CompanyInformationCoveragePage />} />
            <Route path="/research/:ticker" element={<ResearchPage />} />
          </Routes>
          </Suspense>
        </main>

        <footer className="border-t border-edge/50 py-4 text-center text-xs text-faint">
          ProductIntel · ICB Technology product-intelligence · data from SEC filings ·
          baseline trends are not investment advice
        </footer>
      </div>

      {paletteOpen && <CommandPalette onClose={closeSearch} />}
    </>
  );
}
