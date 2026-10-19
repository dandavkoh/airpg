import { useCallback } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { ApiError, apiRequest } from '../../api/client'
import type { CalendarView, Location, SceneView } from '../../api/queries/adventure'
import { useAdminNpcs, useAdminTool, type NpcInfo, type ToolBody } from '../../api/queries/gameMaster'
import type { RegionMap } from '../../api/queries/map'
import { useGameMaster } from '../../api/queries/rules'
import { exportUrl } from '../../api/queries/story'
import { momentText } from '../../lib/gameTime'
import { parseSlash, SLASH_COMMANDS, usage, type ArgValue } from '../../lib/slashCommands'

export interface CommandOutput {
  tone: 'info' | 'error'
  title: string
  lines: string[]
}

class CommandError extends Error {}

const same = (a: string, b: string) => a.toLowerCase() === b.toLowerCase()

/** FP-160–162: runs a slash command through the API (or opens the view that shows the answer). */
export function useSlashCommand(campaignId: string, scene: SceneView, calendar: CalendarView | undefined) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const gameMaster = useGameMaster(campaignId)
  const npcs = useAdminNpcs(campaignId, gameMaster).data
  const tool = useAdminTool(campaignId)
  const base = `/campaigns/${encodeURIComponent(campaignId)}`

  const actorId = useCallback(
    (value: ArgValue | undefined): string | null => {
      if (value === undefined) return null // the player
      const known: { id: string; name: string }[] = [scene.player, ...scene.present, ...(npcs ?? [])]
      const found = known.find((a) => same(a.id, String(value)) || same(a.name, String(value)))
      if (!found) throw new CommandError(t('slash.errors.noActor', { name: value }))
      return found.id
    },
    [scene, npcs, t],
  )

  const toolOf = useCallback(
    async (name: string, v: Partial<Record<string, ArgValue>>): Promise<ToolBody> => {
      const num = (key: string) => Number(v[key])
      switch (name) {
        case 'awardxp':
          return { type: 'award_xp', amount: num('amount'), actor_id: actorId(v.actor) }
        case 'heal':
          return { type: 'heal', actor_id: actorId(v.actor) }
        case 'kill':
          return { type: 'kill', actor_id: actorId(v.actor) ?? scene.player.id }
        case 'incapacitate':
          return { type: 'incapacitate', actor_id: actorId(v.actor) ?? scene.player.id }
        case 'setlevel':
          return { type: 'set_level', level: num('level'), actor_id: actorId(v.actor) }
        case 'needbars': {
          const need = (scene.needs ?? []).find((n) => same(n.id, String(v.need)) || same(n.name, String(v.need)))
          if (!need) throw new CommandError(t('slash.errors.noNeed', { name: v.need }))
          return { type: 'set_need', bar_id: need.id, value: num('value'), actor_id: actorId(v.actor) }
        }
        case 'refill_needs':
          return { type: 'refill_needs', actor_id: actorId(v.actor) }
        case 'teleport': {
          const map = await apiRequest<RegionMap>(`${base}/map/region`)
          const place = map.nodes.find((n) => same(n.id, String(v.location)) || same(n.name, String(v.location)))
          return { type: 'teleport', location_id: place?.id ?? String(v.location) }
        }
        case 'time':
          return { type: 'advance_time', minutes: num('minutes') }
        case 'set_last_seen':
          return { type: 'set_last_seen', minutes_ago: num('minutes') }
        case 'respec_skills':
          return { type: 'respec_skills', actor_id: actorId(v.actor) }
        default:
          return { type: 'respec_abilities', from_level: num('from_level'), to_level: v.to_level === undefined ? null : num('to_level'), actor_id: actorId(v.actor) }
      }
    },
    [actorId, base, scene, t],
  )

  const info = useCallback(
    async (name: string, v: Partial<Record<string, ArgValue>>): Promise<CommandOutput | null> => {
      const out = (lines: string[]): CommandOutput => ({ tone: 'info', title: `/${name}`, lines })
      switch (name) {
        case 'help':
          return out(SLASH_COMMANDS.filter((c) => gameMaster || !c.gm).map((c) => `${usage(c)} — ${t(`slash.describe.${c.name}`)}`))
        case 'weather': {
          const { exposure, weather } = scene.weather
          if (exposure === 'none') return out([t('adventure.weather.indoors')])
          return out([weather ? `${weather.name}: ${weather.description}` : t('adventure.weather.none')])
        }
        case 'vehicle_status': {
          const vehicle = scene.location.vehicle
          if (!vehicle) return out([t('slash.vehicle.none')])
          const when = (time: typeof vehicle.arrival) => (time && calendar ? t('news.when', momentText(calendar.calendar, time, i18n.language)) : '')
          return out([
            t('slash.vehicle.is', { name: scene.location.name }),
            ...(vehicle.departure ? [t('slash.vehicle.departs', { when: when(vehicle.departure) })] : []),
            ...(vehicle.arrival ? [t('slash.vehicle.arrives', { when: when(vehicle.arrival) })] : []),
          ])
        }
        case 'locate': {
          const found = (npcs ?? []).filter((n: NpcInfo) => n.name.toLowerCase().includes(String(v.name).toLowerCase()))
          if (found.length === 0) return out([t('slash.errors.noActor', { name: v.name })])
          const lines = await Promise.all(
            found.map(async (n) => {
              if (!n.location_id) return t('slash.locate.nowhere', { name: n.name })
              const place = await apiRequest<Location>(`${base}/locations/${encodeURIComponent(n.location_id)}`)
              return t('slash.locate.at', { name: n.name, place: place.name })
            }),
          )
          return out(lines)
        }
        case 'export_history': {
          const link = document.createElement('a')
          link.href = exportUrl(campaignId, 'markdown')
          link.download = `${campaignId}.md`
          link.click()
          return out([t('slash.exported')])
        }
      }
      const views: Record<string, string> = {
        calendar_info: 'calendar',
        world_outline: 'map?tab=world',
        scheduled: 'story?tab=scheduled',
        scene_summaries: 'story?tab=scenes',
        plot_analysis: 'story?tab=plot',
        list_npcs: 'game-master',
      }
      const view = views[name]
      if (view) void navigate(`${base}/${view}`)
      return null
    },
    [base, calendar, campaignId, gameMaster, i18n.language, navigate, npcs, scene, t],
  )

  return useCallback(
    async (text: string): Promise<CommandOutput | null> => {
      const parsed = parseSlash(text, gameMaster)
      if (!parsed.ok) {
        return { tone: 'error', title: text, lines: [t(`slash.errors.${parsed.error}`, { command: parsed.command, arg: parsed.arg })] }
      }
      const { command, values } = parsed
      try {
        if (!command.gm || ['list_npcs', 'locate', 'plot_analysis'].includes(command.name)) return await info(command.name, values)
        await tool.mutateAsync(await toolOf(command.name, values))
        return { tone: 'info', title: `/${command.name}`, lines: [t('slash.done')] }
      } catch (error) {
        const message =
          error instanceof CommandError
            ? error.message
            : error instanceof ApiError
              ? [t(`errors.${error.code}`, { defaultValue: error.title }), error.detail].filter(Boolean).join(' — ')
              : t('errors.unexpected')
        return { tone: 'error', title: `/${command.name}`, lines: [message] }
      }
    },
    [gameMaster, info, t, tool, toolOf],
  )
}
