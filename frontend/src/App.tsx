import { BrowserRouter, Link, NavLink, Route, Routes } from 'react-router'
import { AssetDetailPage } from './pages/AssetDetail.tsx'
import { AssetsPage } from './pages/Assets.tsx'
import { OverviewPage } from './pages/Overview.tsx'

export default function App() {
  return (
    <BrowserRouter>
      <div className="app">
        <header className="app-header">
          <Link to="/" className="brand">
            Casablanca Stock Exchange
          </Link>
          <nav aria-label="Main" className="nav">
            <NavLink to="/" end className="nav-link">
              Overview
            </NavLink>
            <NavLink to="/assets" className="nav-link">
              Assets
            </NavLink>
          </nav>
        </header>
        <main className="app-main">
          <Routes>
            <Route path="/" element={<OverviewPage />} />
            <Route path="/assets" element={<AssetsPage />} />
            <Route path="/assets/:symbol" element={<AssetDetailPage />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}

function NotFound() {
  return (
    <div className="status">
      <p>Page not found.</p>
      <Link to="/" className="back-link">
        ← Overview
      </Link>
    </div>
  )
}
