import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { findTheme } from './registry'
import { useTheme } from './useTheme'

interface ThemePreviewProps {
  /** A world profile's `ui_theme`; empty or unknown shows the app default, as a campaign would. */
  themeId: string | null | undefined
}

/**
 * A small sample in the given theme, without switching the page (architecture §6.1): the tokens apply
 * to everything under `data-theme`, so this box alone takes the theme's colours and fonts.
 */
export function ThemePreview({ themeId }: ThemePreviewProps) {
  const { t } = useTranslation()
  const { theme: appTheme } = useTheme()
  const theme = findTheme(themeId) ?? appTheme

  useEffect(() => {
    theme.loadFonts().catch((error: unknown) => {
      console.error(`theme "${theme.id}": fonts failed to load`, error)
    })
  }, [theme])

  return (
    <figure
      data-theme={theme.id}
      data-testid="theme-preview"
      className="rounded-lg border border-border-subtle bg-surface-base p-4 font-ui text-text-primary"
    >
      <figcaption className="font-display text-lg">{t('themePreview.caption', { name: t(`themes:${theme.id}`) })}</figcaption>
      <p className="mt-3 rounded-md bg-surface-reading p-3 font-narrative text-text-on-reading">{t('themePreview.sample')}</p>
      <p className="mt-3 flex flex-wrap items-center gap-3 text-sm">
        <span className="rounded-md bg-accent-action px-3 py-1 font-semibold text-text-on-accent">
          {t('themePreview.action')}
        </span>
        <span className="text-accent-ai">{t('themePreview.ai')}</span>
      </p>
    </figure>
  )
}
