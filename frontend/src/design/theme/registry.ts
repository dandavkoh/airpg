import i18n, { type Language } from '../../i18n'
import * as registered from '../../themes'
import { DEFAULT_THEME_ID } from '../../themes/default'
import type { ThemeEffects } from '../effects/effects'

/** What a theme folder exports from its `theme.ts` (architecture §6.1). */
export interface ThemeManifest {
  /** Language-neutral id, also the value of `data-theme` and of `WorldProfile.ui_theme`. */
  id: string
  /** Display name per UI language; registered as i18n key `themes:<id>`. */
  names: Record<Language, string>
  effects: ThemeEffects
  /** Loads the theme's self-hosted fonts; called only when the theme becomes active. */
  loadFonts: () => Promise<unknown>
}

export const themes: readonly ThemeManifest[] = Object.values(registered)

for (const theme of themes) {
  for (const [language, name] of Object.entries(theme.names)) {
    i18n.addResource(language, 'themes', theme.id, name)
  }
}

const byId = new Map(themes.map((theme) => [theme.id, theme]))

export function findTheme(id: string | null | undefined): ThemeManifest | undefined {
  return id == null ? undefined : byId.get(id)
}

/** The app default when nothing else applies; survives the default theme being removed. */
export function fallbackTheme(): ThemeManifest {
  const theme = findTheme(DEFAULT_THEME_ID) ?? themes[0]
  if (!theme) throw new Error('src/themes/index.ts registers no theme')
  return theme
}

export interface ThemeChoice {
  /** Player's per-campaign override (preference). */
  campaignOverride?: string | null
  /** `WorldProfile.ui_theme`, optional. */
  worldTheme?: string | null
  /** App default from the settings. */
  appDefault?: string | null
}

/** Campaign override before world profile before app default; unknown ids fall back silently. */
export function resolveTheme({ campaignOverride, worldTheme, appDefault }: ThemeChoice): ThemeManifest {
  return findTheme(campaignOverride) ?? findTheme(worldTheme) ?? findTheme(appDefault) ?? fallbackTheme()
}
