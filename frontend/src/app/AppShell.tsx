import { useTranslation } from 'react-i18next'
import { Outlet } from 'react-router'

export function AppShell() {
  const { t } = useTranslation()
  return (
    <div className="min-h-dvh">
      <a href="#main" className="sr-only focus:not-sr-only">
        {t('app.skipToContent')}
      </a>
      <header>
        <h1>{t('app.name')}</h1>
      </header>
      <main id="main">
        <Outlet />
      </main>
    </div>
  )
}
