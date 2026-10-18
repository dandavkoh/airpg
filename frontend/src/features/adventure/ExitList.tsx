import { useTranslation } from 'react-i18next'
import type { SceneView } from '../../api/queries/adventure'
import { Badge } from '../../design/primitives/Badge'
import { Button } from '../../design/primitives/Button'

interface ExitListProps {
  exits: SceneView['exits']
  language: string
  onMove: (exitId: string) => void
  /** A turn or another move is under way: the exits stay focusable but do nothing. */
  busy: boolean
  /** The exit being travelled through. */
  moving: string | null
}

/** FP-064: the ways out of the current place as actions; the backend checks and moves. */
export function ExitList({ exits, language, onMove, busy, moving }: ExitListProps) {
  const { t } = useTranslation()
  if (exits.length === 0) return <p className="font-ui text-sm text-text-muted">{t('adventure.scene.noExits')}</p>
  return (
    <ul className="flex flex-col gap-2">
      {exits.map((exit) => (
        <li key={exit.id}>
          <Button
            variant="secondary"
            className="w-full flex-wrap justify-between py-2 text-start"
            aria-disabled={busy}
            onClick={() => !busy && onMove(exit.id)}
          >
            <span lang={language}>{t('adventure.scene.goTo', { name: exit.name })}</span>
            <span className="flex shrink-0 items-center gap-2 text-sm font-normal text-text-muted">
              {moving === exit.id
                ? t('adventure.scene.travelling')
                : t('adventure.scene.minutes', { count: exit.travel_minutes })}
              {!exit.explored && <Badge tone="info">{t('adventure.scene.unexplored')}</Badge>}
            </span>
          </Button>
        </li>
      ))}
    </ul>
  )
}
