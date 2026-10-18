import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink, Outlet, useParams } from 'react-router'
import { useScene, type SceneView } from '../api/queries/adventure'
import { useTheme } from '../design/theme/useTheme'
import { ChoiceDialog } from './ChoiceDialog'

const VIEWS = [
  { to: '', key: 'campaignNav.adventure' },
  { to: 'character', key: 'campaignNav.character' },
  { to: 'quests', key: 'campaignNav.quests' },
] as const

const linkClass = ({ isActive }: { isActive: boolean }) =>
  `inline-flex min-h-11 items-center rounded-md px-3 font-ui font-semibold ${
    isActive ? 'bg-surface-sunken text-accent-action' : 'text-text-primary hover:text-accent-action'
  }`

/** Route `/campaigns/:campaignId/*`: the campaign's theme, its views, and the open choice (FP-020). */
export function CampaignLayout() {
  const { campaignId = '' } = useParams()
  const { t } = useTranslation()
  const scene = useScene(campaignId)
  useCampaignTheme(campaignId, scene.data)
  return (
    <div className="flex flex-col gap-3">
      <nav aria-label={t('campaignNav.label')}>
        <ul className="flex flex-wrap gap-1">
          {VIEWS.map((view) => (
            <li key={view.key}>
              <NavLink to={view.to} end className={linkClass}>
                {t(view.key)}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <Outlet />
      <ChoiceDialog campaignId={campaignId} language={scene.data?.language} />
    </div>
  )
}

/** Every view of a campaign runs in its theme: world profile, or the player's override (NF-15). */
function useCampaignTheme(campaignId: string, scene: SceneView | undefined) {
  const { setCampaign } = useTheme()
  const worldTheme = scene?.ui_theme ?? null
  const known = scene !== undefined
  useEffect(() => {
    if (!known) return
    setCampaign({ campaignId, worldTheme })
    return () => setCampaign(null)
  }, [campaignId, worldTheme, known, setCampaign])
}
