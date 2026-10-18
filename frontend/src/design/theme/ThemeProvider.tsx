import { createContext, useCallback, useLayoutEffect, useMemo, useState, type ReactNode } from 'react'
import { resolveTheme, type ThemeChoice, type ThemeManifest } from './registry'

/** Preference only (frontend/AGENTS.md §6): never game-relevant. */
export const APP_THEME_STORAGE_KEY = 'app-theme'

function readAppTheme(): string | null {
  try {
    return localStorage.getItem(APP_THEME_STORAGE_KEY)
  } catch {
    return null // storage blocked: the registry default applies
  }
}

export interface ThemeContextValue {
  theme: ThemeManifest
  setAppTheme: (id: string) => void
}

export const ThemeContext = createContext<ThemeContextValue | null>(null)

interface ThemeProviderProps extends Omit<ThemeChoice, 'appDefault'> {
  children: ReactNode
}

/** Resolves the active theme, puts it on `<html data-theme>` and loads its fonts. */
export function ThemeProvider({ campaignOverride, worldTheme, children }: ThemeProviderProps) {
  const [appTheme, setAppThemeState] = useState(readAppTheme)
  const theme = resolveTheme({ campaignOverride, worldTheme, appDefault: appTheme })

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme.id
    theme.loadFonts().catch((error: unknown) => {
      // Fallback fonts from the token stack still render; nothing to show the player.
      console.error(`theme "${theme.id}": fonts failed to load`, error)
    })
  }, [theme])

  const setAppTheme = useCallback((id: string) => {
    try {
      localStorage.setItem(APP_THEME_STORAGE_KEY, id)
    } catch {
      // storage blocked: the choice lasts for this page only
    }
    setAppThemeState(id)
  }, [])

  const value = useMemo(() => ({ theme, setAppTheme }), [theme, setAppTheme])
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}
