import { OverviewPage } from './pages/Overview.tsx'

export default function App() {
  return (
    <div className="app">
      <header className="app-header">
        <span className="brand">Casablanca Stock Exchange</span>
        <nav aria-label="Main">
          <a href="/" className="nav-link" aria-current="page">
            Overview
          </a>
        </nav>
      </header>
      <main className="app-main">
        <OverviewPage />
      </main>
    </div>
  )
}
