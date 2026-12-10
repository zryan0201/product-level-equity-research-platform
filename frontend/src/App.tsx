import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Routes, Route, Link, useNavigate } from "react-router-dom";
import Starfield from "./components/Starfield";
import CommandPalette from "./components/CommandPalette";
import HomePage from "./pages/HomePage";
import LoadingHint from "./components/LoadingHint";
import { GitCompareArrows, ListFilter } from "lucide-react";

const CompanyPage = lazy(() => import("./pages/CompanyPage"));
const RevenueCoveragePage = lazy(() => import("./pages/RevenueCoveragePage"));
const CompanyInformationCoveragePage = lazy(() => import("./pages/CompanyInformationCoveragePage"));
const ResearchPage = lazy(() => import("./pages/ResearchPage"));

export default function App() {
  const [paletteOpen, setPaletteOpen] = useState(false);
  const searchTrigger = useRef<HTMLElement | null>(null);
  const navigate = useNavigate();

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
      <Starfield />
      <div className="min-h-full flex flex-col">
        <header className="sticky top-0 z-30 border-b border-edge/60 bg-void/70 backdrop-blur-md">
          <div className="mx-auto max-w-[1400px] px-4 sm:px-5 h-14 flex items-center gap-2 sm:gap-4">
            <Link to="/" className="flex items-center gap-2.5 group">
              <span className="relative inline-flex h-7 w-7 items-center justify-center">
                <span className="absolute inset-0 rounded-full bg-accent/30 blur-md group-hover:bg-accent/50 transition" />
                <span className="relative h-3 w-3 rounded-full bg-gradient-to-br from-accent2 to-accent shadow-glow" />
              </span>
              <span className="font-semibold tracking-tight">
                Product<span className="text-accent2">Intel</span>
              </span>
              <span className="hidden lg:inline-flex"><span className="chip ml-1">Technology Galaxy</span></span>
            </Link>
            <div className="flex-1" />
            <Link to="/research/PLTR" aria-label="Research" title="Offering research" className="text-sm text-dim hover:text-ink p-1"><GitCompareArrows size={18} className="sm:hidden"/><span className="hidden sm:inline">Research</span></Link>
            <Link to="/revenue-coverage" aria-label="Coverage" title="Revenue coverage" className="text-sm text-dim hover:text-ink p-1"><ListFilter size={18} className="sm:hidden"/><span className="hidden sm:inline">Coverage</span></Link>
            <button
              onClick={(event) => openSearch(event.currentTarget)}
              aria-label="Search companies and products"
              aria-haspopup="dialog"
              title="Search companies and products"
              className="flex items-center gap-3 rounded-xl border border-edge bg-panel/70 px-3 py-1.5 text-sm text-dim hover:text-ink hover:border-accent/50 transition"
            >
              <SearchIcon />
              <span className="hidden md:inline">Search companies & products</span>
              <span className="kbd ml-2 hidden md:inline">⌘K</span>
            </button>
          </div>
        </header>

        <main className="flex-1">
          <Suspense fallback={<div className="py-16" role="status"><LoadingHint label="Opening workspace…" /></div>}>
          <Routes>
            <Route path="/" element={<HomePage onSearch={(event) => openSearch(event.currentTarget)} />} />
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

      {paletteOpen && <CommandPalette
        onClose={closeSearch}
        onPick={(ticker) => {
          setPaletteOpen(false);
          navigate(`/company/${encodeURIComponent(ticker)}`);
        }}
      />}
    </>
  );
}

function SearchIcon() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <circle cx="11" cy="11" r="7" />
      <path d="m21 21-4.3-4.3" />
    </svg>
  );
}
