import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, Route, Routes, useLocation } from 'react-router'
import { CommandPalette, PAGES } from './components/CommandPalette'
import { ErrorBoundary } from './components/ErrorBoundary'
import { ThemeToggle } from './components/ThemeToggle'
import { useAlerts } from './lib/alerts'
import { formatNumber } from './lib/format'
import { useCanChange } from './lib/me'
import { About } from './pages/About'
import { Check } from './pages/Check'
import { Model } from './pages/Model'
import { Overview } from './pages/Overview'
import { Queue } from './pages/Queue'
import { Reports } from './pages/Reports'
import { Rules } from './pages/Rules'

const isMac = navigator.platform.startsWith('Mac')

function Shell() {
  const [searching, setSearching] = useState(false)
  const { pathname } = useLocation()
  const onCase = pathname.startsWith('/cases/')
  const alerts = useAlerts()
  const canChange = useCanChange()

  // On a phone the menu scrolls sideways. Keep the current page in view.
  const nav = useRef<HTMLElement>(null)
  useEffect(() => {
    const current = nav.current?.querySelector<HTMLElement>('.active')
    if (nav.current && current) {
      nav.current.scrollLeft = current.offsetLeft - (nav.current.clientWidth - current.offsetWidth) / 2
    }
  }, [pathname, alerts?.open_cases, alerts?.waiting_reports])

  const counts: Record<string, { count: number; of: string } | undefined> = {
    '/': alerts && { count: alerts.open_cases, of: 'open cases' },
    '/reports': alerts && { count: alerts.waiting_reports, of: 'waiting' },
  }

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setSearching((open) => !open)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="topbar">
        <Link to="/" className="wordmark">
          Countersign
        </Link>
        <nav ref={nav} aria-label="Pages">
          {PAGES.map((page) => {
            const badge = counts[page.path]
            return (
            <NavLink
              key={page.path}
              to={page.path}
              end={page.path === '/'}
              className={({ isActive }) => (isActive || (page.path === '/' && onCase) ? 'active' : '')}
            >
              {page.short ?? page.label}{' '}
              {badge && badge.count > 0 && (
                <span className="count">
                  {formatNumber(badge.count)}
                  <span className="visually-hidden"> {badge.of}</span>
                </span>
              )}
            </NavLink>
            )
          })}
        </nav>
        <button type="button" className="search-button" onClick={() => setSearching(true)} aria-label="Search">
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
            <circle cx="10.5" cy="10.5" r="6" />
            <path d="m15 15 5 5" />
          </svg>
          <span>Find a payment</span>
          <kbd>{isMac ? '⌘K' : 'Ctrl K'}</kbd>
        </button>
        <ThemeToggle />
      </header>
      {!canChange && (
        <p className="visitor">
          This is a read-only demo with sample payments. <a href="/sign-in">Sign in to make changes</a>
        </p>
      )}
      <main id="main" tabIndex={-1}>
        <ErrorBoundary key={onCase ? '/' : pathname}>
          <Outlet />
        </ErrorBoundary>
      </main>
      {pathname !== '/' && !onCase && (
        <footer className="footer">
          <p>Countersign began as a DTU Hackathon 2025 project.</p>
          <Link to="/about">How it works</Link>
          <a href="/docs">API reference</a>
        </footer>
      )}
      {searching && <CommandPalette onClose={() => setSearching(false)} />}
    </>
  )
}

export function App() {
  return (
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<Queue />} />
        <Route path="cases/:id" element={<Queue />} />
        <Route path="check" element={<Check />} />
        <Route path="rules" element={<Rules />} />
        <Route path="reports" element={<Reports />} />
        <Route path="overview" element={<Overview />} />
        <Route path="model" element={<Model />} />
        <Route path="about" element={<About />} />
        <Route
          path="*"
          element={
            <div className="notice">
              <p>There is no page at this address.</p>
              <Link className="button" to="/">
                Go to the queue
              </Link>
            </div>
          }
        />
      </Route>
    </Routes>
  )
}
