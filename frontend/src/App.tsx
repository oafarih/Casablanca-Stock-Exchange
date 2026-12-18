import { BrowserRouter, Link, NavLink, Route, Routes } from 'react-router'
import { AssetDetailPage } from './pages/AssetDetail.tsx'
import { AssetsPage } from './pages/Assets.tsx'
import { IndexDetailPage } from './pages/IndexDetail.tsx'
import { IndicesPage } from './pages/Indices.tsx'
import { NewsPage } from './pages/News.tsx'
import { NewsArticlePage } from './pages/NewsArticle.tsx'
import { OverviewPage } from './pages/Overview.tsx'
import { SectorsPage } from './pages/Sectors.tsx'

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
            <NavLink to="/sectors" className="nav-link">
              Sectors
            </NavLink>
            <NavLink to="/indices" className="nav-link">
              Indices
            </NavLink>
            <NavLink to="/news" className="nav-link">
              News
            </NavLink>
          </nav>
        </header>
        <main className="app-main">
          <Routes>
            <Route path="/" element={<OverviewPage />} />
            <Route path="/assets" element={<AssetsPage />} />
            <Route path="/assets/:symbol" element={<AssetDetailPage />} />
            <Route path="/sectors" element={<SectorsPage />} />
            <Route path="/indices" element={<IndicesPage />} />
            <Route path="/indices/:name" element={<IndexDetailPage />} />
            <Route path="/news" element={<NewsPage />} />
            <Route path="/news/:id" element={<NewsArticlePage />} />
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
