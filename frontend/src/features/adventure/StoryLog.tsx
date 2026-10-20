import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { HistoryEntry } from '../../api/queries/adventure'
import type { TurnRecord } from '../../api/sse'
import { TextReveal } from '../../design/effects/TextReveal'
import { AttackCard } from './AttackCard'
import { ChangeSummary } from './ChangeSummary'
import type { NameOf } from './describeChange'
import { paragraphs } from './paragraphs'
import { RollCard } from '../../design/game/RollCard'
import { rollOfEvent, rollOfTurn } from './rolls'
import { SpellLine } from './SpellLine'
import { StoryEntry } from './StoryEntry'
import type { LiveTurn } from './useTurn'

interface StoryLogProps {
  campaignId: string
  entries: HistoryEntry[]
  /** Campaign language (BCP-47) for every narration container. */
  language: string
  live: LiveTurn | null
  /** Known finished turns (recent ones and those played in this tab); their roll card and changes go with their narration. */
  turns: TurnRecord[]
  nameOf: NameOf
  /** False while the phone layout shows the scene instead; scrolling a hidden log does nothing. */
  shown: boolean
}

/**
 * The story so far (FP-140). Entries already there when the page opened appear without an effect;
 * new paragraphs appear with the theme's text effect, and a streamed turn only once.
 * ponytail: renders every loaded entry (HISTORY_LIMIT); virtualise when a measured log gets slow.
 */
export function StoryLog({ campaignId, entries, language, live, turns, nameOf, shown }: StoryLogProps) {
  const { t } = useTranslation()
  const scroller = useRef<HTMLDivElement>(null)
  const [initial] = useState(() => new Set(entries.map((entry) => entry.id)))
  // by entry id, not by text: narrations may repeat (turn logs before S50 have no id and show no card)
  const byEntry = new Map(turns.flatMap((turn) => (turn.entry_id ? [[turn.entry_id, turn] as const] : [])))
  const byNpcEntry = new Map(turns.flatMap((turn) => (turn.npc_turns?.entry_id ? [[turn.npc_turns.entry_id, turn] as const] : [])))

  // the newest text is where the reader is: keep the log scrolled to its end
  const end = `${shown}:${entries.length}:${live?.narration.length ?? 0}:${live?.roll ? 1 : 0}`
  useEffect(() => {
    const node = scroller.current
    if (node) node.scrollTop = node.scrollHeight
  }, [end])

  return (
    // focusable, so keyboard users can scroll back through the story
    <div
      ref={scroller}
      role="region"
      aria-label={t('adventure.storySoFar')}
      tabIndex={0}
      className="flex min-h-0 grow flex-col gap-4 overflow-y-auto pe-1"
    >
      <ol className="flex flex-col gap-4">
        {entries.map((entry) => {
          const npcTurn = byNpcEntry.get(entry.id)
          const turn = npcTurn ? undefined : byEntry.get(entry.id)
          const roll = turn && rollOfTurn(turn)
          const attacks = (npcTurn ? npcTurn.npc_turns?.attacks : turn?.attacks) ?? []
          return (
            <li key={entry.id} className="flex flex-col gap-3">
              {roll && <RollCard roll={roll} />}
              <StoryEntry
                campaignId={campaignId}
                entry={entry}
                language={language}
                animate={!initial.has(entry.id) && !turn && !npcTurn}
              >
                {attacks.map((attack, index) => (
                  <AttackCard key={index} attack={attack} nameOf={nameOf} />
                ))}
              </StoryEntry>
              {turn?.spell && <SpellLine spell={turn.spell} />}
              {turn && <ChangeSummary turn={turn} nameOf={nameOf} />}
            </li>
          )
        })}
        {live && <LiveEntry live={live} language={language} />}
      </ol>
    </div>
  )
}

function LiveEntry({ live, language }: { live: LiveTurn; language: string }) {
  const { t } = useTranslation()
  const shown = paragraphs(live.narration)
  return (
    <li className="flex flex-col gap-3" aria-busy="true">
      <div className="ms-auto max-w-prose rounded-lg border-s-4 border-accent-action bg-surface-raised px-4 py-2 font-ui">
        <span className="block text-xs text-text-muted">{t('adventure.you')}</span>
        <p className="whitespace-pre-line">{live.text}</p>
      </div>
      {live.roll && <RollCard roll={rollOfEvent(live.roll)} />}
      {shown.length > 0 && (
        <div className="flex flex-col gap-3 rounded-lg bg-surface-reading px-5 py-4 font-narrative text-lg leading-relaxed text-text-on-reading">
          {shown.map((text, index) => (
            <TextReveal key={index} lang={language}>
              {text}
            </TextReveal>
          ))}
        </div>
      )}
    </li>
  )
}
