import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink, Outlet, useMatch, useParams, useSearchParams } from 'react-router'
import { useQuestOffers, useScene, type SceneView } from '../api/queries/adventure'
import { useAbilitySelection, useSheet } from '../api/queries/character'
import { useGameMaster } from '../api/queries/rules'
import { useTheme } from '../design/theme/useTheme'
import { CHOICE_PARAM } from '../lib/choice'
import { ChoiceDialog } from './ChoiceDialog'
import { ItemDialogs } from './ItemDialogs'
import { PictureDialog } from './PictureDialog'

const VIEWS = [
  { to: '', key: 'campaignNav.adventure' },
  { to: 'map', key: 'campaignNav.map' },
  { to: 'news', key: 'campaignNav.news' },
  { to: 'character', key: 'campaignNav.character' },
  { to: 'party', key: 'campaignNav.party' },
  { to: 'factions', key: 'campaignNav.factions' },
  { to: 'quests', key: 'campaignNav.quests' },
  { to: 'relationships', key: 'campaignNav.relationships' },
  { to: 'story', key: 'campaignNav.story' },
  { to: 'lorebooks', key: 'campaignNav.lorebooks' },
  { to: 'stats', key: 'campaignNav.stats' },
  { to: 'calendar', key: 'campaignNav.calendar' },
  { to: 'rules', key: 'campaignNav.rules' },
] as const
/** FP-162: shown only in game master mode. */
const GM_VIEW = { to: 'game-master', key: 'campaignNav.gameMaster' } as const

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
  useOpenPendingAbilities(campaignId)
  useOpenWaitingSpells(campaignId)
  useOpenNewQuestOffers(campaignId)
  const gameMaster = useGameMaster(campaignId)
  const views = gameMaster ? [...VIEWS, GM_VIEW] : VIEWS
  return (
    <div className="flex flex-col gap-3">
      {gameMaster && (
        // FP-162: the mode is always visible while it is on
        <p role="status" className="flex flex-wrap items-center gap-2 rounded-md border-2 border-status-warning bg-surface-raised px-3 py-2 font-ui">
          <span aria-hidden="true">⚙</span>
          <strong>{t('gm.on')}</strong>
          <span className="text-text-muted">{t('gm.onHint')}</span>
          <NavLink to="rules" className="underline underline-offset-4 hover:text-accent-action">
            {t('gm.toRules')}
          </NavLink>
        </p>
      )}
      {/* one row that scrolls sideways on a phone, so the adventure keeps its height (§9) */}
      <nav aria-label={t('campaignNav.label')} className="overflow-x-auto">
        <ul className="flex gap-1 whitespace-nowrap">
          {views.map((view) => (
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
      <ItemDialogs campaignId={campaignId} playerId={scene.data?.player.id} language={scene.data?.language ?? 'en'} />
      <PictureDialog campaignId={campaignId} />
    </div>
  )
}

/**
 * FP-020: a quest the story offers (in a turn, an event, on load) opens the choice dialog by itself,
 * once per offer; closed, it is reopened from the quest log or by a blocked turn (409). The quest log
 * shows open offers itself, so it opens no dialog over them.
 */
function useOpenNewQuestOffers(campaignId: string) {
  const offers = useQuestOffers(campaignId, true).data
  const onQuestLog = useMatch('/campaigns/:campaignId/quests') !== null
  const [, setParams] = useSearchParams()
  const shown = useRef(new Set<string>())
  useEffect(() => {
    const fresh = (offers ?? []).filter((offer) => !shown.current.has(offer.id))
    if (fresh.length === 0) return
    fresh.forEach((offer) => shown.current.add(offer.id))
    if (onQuestLog) return
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        next.set(CHOICE_PARAM, 'quest_offer')
        return next
      },
      { replace: true },
    )
  }, [offers, onQuestLog, setParams])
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

/**
 * FP-034 (legacy `isPlayerAbilitySelectionBlockingGameplay`): a level waiting for its abilities opens the
 * choice dialog by itself once when the campaign loads; closed, it is reopened from the sheet or by a
 * blocked turn (409).
 */
function useOpenPendingAbilities(campaignId: string) {
  const pending = useAbilitySelection(campaignId).data
  const [, setParams] = useSearchParams()
  const opened = useRef<string | null>(null)
  useEffect(() => {
    if (!pending || opened.current === campaignId) return
    opened.current = campaignId
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        next.set(CHOICE_PARAM, 'ability_selection')
        return next
      },
      { replace: true },
    )
  }, [pending, campaignId, setParams])
}

/**
 * FP-182: a spell learned at the spell limit waits for the player's answer; the choice dialog opens by
 * itself once per waiting spell. Closed, it is reopened from the sheet or by a blocked turn (409).
 */
function useOpenWaitingSpells(campaignId: string) {
  const waiting = useSheet(campaignId).data?.player.pending_spells
  const [, setParams] = useSearchParams()
  const shown = useRef(new Set<string>())
  useEffect(() => {
    const fresh = (waiting ?? []).filter((spell) => !shown.current.has(spell.id))
    if (fresh.length === 0) return
    fresh.forEach((spell) => shown.current.add(spell.id))
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        next.set(CHOICE_PARAM, 'spell_swap')
        return next
      },
      { replace: true },
    )
  }, [waiting, setParams])
}
