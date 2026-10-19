import { useTranslation } from 'react-i18next'
import { Link, NavLink, Outlet } from 'react-router'
import { AiStatusBanner } from './AiStatusBanner'

const NAV = [
  { to: '/', key: 'nav.campaigns' },
  { to: '/world-profiles', key: 'nav.worldProfiles' },
  { to: '/settings', key: 'nav.settings' },
  { to: '/diagnostics', key: 'nav.diagnostics' },
] as const

const navClass = ({ isActive }: { isActive: boolean }) =>
  `inline-flex min-h-11 items-center rounded-md px-3 font-ui font-semibold ${
    isActive ? 'bg-surface-sunken text-accent-action' : 'text-text-primary hover:text-accent-action'
  }`

export function AppShell() {
  const { t } = useTranslation()
  return (
    <div className="min-h-dvh">
      <a href="#main" className="sr-only focus:not-sr-only">
        {t('app.skipToContent')}
      </a>
      <header className="border-b border-border-subtle bg-surface-raised">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-2 px-4 py-2">
          <Link to="/" className="shrink-0 font-display text-2xl text-text-primary">
            {t('app.name')}
          </Link>
          {/* one row that scrolls sideways on a phone, so the header keeps its height (§9) */}
          <nav aria-label={t('nav.label')} className="min-w-0 overflow-x-auto">
            <ul className="flex gap-1 whitespace-nowrap">
              {NAV.map((item) => (
                <li key={item.to}>
                  <NavLink to={item.to} end className={navClass}>
                    {t(item.key)}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
        </div>
      </header>
      <AiStatusBanner />
      <main id="main" tabIndex={-1} className="mx-auto max-w-5xl px-4 py-8">
        <Outlet />
      </main>
    </div>
  )
}
