import { createContext, useCallback, useLayoutEffect, useMemo, useState, type ReactNode } from 'react'
import { resolveTheme, type ThemeChoice, type ThemeManifest } from './registry'

/** Preference only (frontend/AGENTS.md §6): never game-relevant. */
export const APP_THEME_STORAGE_KEY = 'app-theme'
/** Per-campaign override, also a preference: `campaign-theme:<campaign id>`. */
export const campaignThemeKey = (campaignId: string) => `campaign-theme:${campaignId}`

function read(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null // storage blocked: the next rule of the order applies
  }
}

function write(key: string, value: string | null): void {
  try {
    if (value === null) localStorage.removeItem(key)
    else localStorage.setItem(key, value)
  } catch {
    // storage blocked: the choice lasts for this page only
  }
}

/** The campaign a page is in: its world profile's theme and the player's override. */
export interface CampaignTheme {
  campaignId: string
  worldTheme: string | null
}

export interface ThemeContextValue {
  theme: ThemeManifest
  setAppTheme: (id: string) => void
  /** Set while a page shows a campaign (S19); `null` when it leaves. */
  setCampaign: (campaign: CampaignTheme | null) => void
  /** The current campaign's override, or `null` for its world profile's theme. */
  campaignOverride: string | null
  setCampaignOverride: (id: string | null) => void
}

export const ThemeContext = createContext<ThemeContextValue | null>(null)

interface ThemeProviderProps extends Omit<ThemeChoice, 'appDefault'> {
  children: ReactNode
}

/** Resolves the active theme, puts it on `<html data-theme>` and loads its fonts. */
export function ThemeProvider({ campaignOverride, worldTheme, children }: ThemeProviderProps) {
  const [appTheme, setAppThemeState] = useState(() => read(APP_THEME_STORAGE_KEY))
  const [campaign, setCampaignState] = useState<CampaignTheme | null>(null)
  const [override, setOverride] = useState<string | null>(null)
  const theme = resolveTheme({
    campaignOverride: campaignOverride ?? override,
    worldTheme: worldTheme ?? campaign?.worldTheme,
    appDefault: appTheme,
  })

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme.id
    theme.loadFonts().catch((error: unknown) => {
      // Fallback fonts from the token stack still render; nothing to show the player.
      console.error(`theme "${theme.id}": fonts failed to load`, error)
    })
  }, [theme])

  const setAppTheme = useCallback((id: string) => {
    write(APP_THEME_STORAGE_KEY, id)
    setAppThemeState(id)
  }, [])

  const setCampaign = useCallback((next: CampaignTheme | null) => {
    setCampaignState(next)
    setOverride(next ? read(campaignThemeKey(next.campaignId)) : null)
  }, [])

  const setCampaignOverride = useCallback(
    (id: string | null) => {
      if (campaign) write(campaignThemeKey(campaign.campaignId), id)
      setOverride(id)
    },
    [campaign],
  )

  const value = useMemo(
    () => ({ theme, setAppTheme, setCampaign, campaignOverride: override, setCampaignOverride }),
    [theme, setAppTheme, setCampaign, override, setCampaignOverride],
  )
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}
