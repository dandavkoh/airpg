import { useCallback, useEffect, useRef, useState, type RefObject } from 'react'
import { useTranslation } from 'react-i18next'
import type { HistoryEntry } from '../../api/queries/adventure'
import type { TurnRecord } from '../../api/sse'
import { DiceRoll } from '../../design/effects/DiceRoll'
import { TextReveal } from '../../design/effects/TextReveal'
import { Button } from '../../design/primitives/Button'
import { AttackCard } from './AttackCard'
import { ChangeSummary } from './ChangeSummary'
import { InitiativeCard } from './Initiative'
import type { NameOf } from './describeChange'
import { paragraphs } from './paragraphs'
import { RollCard } from '../../design/game/RollCard'
import { rollOfEvent, rollOfTurn } from './rolls'
import { SpellLine } from './SpellLine'
import { StoryEntry } from './StoryEntry'
import type { LiveTurn, RollEvent } from './useTurn'

/** Pixels from the end that still count as "at the end" (rounding, a last line partly shown). */
const END_SLACK_PX = 24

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

  // the thrown die belongs to the log, not to the live entry: it waits for "Continue" even after the turn ends;
  // a dismissed roll is remembered, so the still running turn does not throw it again
  const [thrown, setThrown] = useState<{ roll: RollEvent; landed: boolean; dismissed: boolean; count: number } | null>(
    null,
  )
  const roll = live?.roll ?? null
  if (roll && roll !== thrown?.roll) {
    setThrown({ roll, landed: false, dismissed: false, count: (thrown?.count ?? 0) + 1 })
  }
  const landDie = useCallback(() => setThrown((current) => current && { ...current, landed: true }), [])
  const dismissDie = useCallback(() => setThrown((current) => current && { ...current, landed: true, dismissed: true }), [])

  const liveEntry = useRef<HTMLLIElement>(null)
  const [atEnd, setAtEnd] = useState(true)
  const measure = () => {
    const node = scroller.current
    if (node) setAtEnd(node.scrollHeight - node.scrollTop - node.clientHeight <= END_SLACK_PX)
  }
  const toEnd = () => {
    const node = scroller.current
    if (node) node.scrollTop = node.scrollHeight
    measure()
  }

  // opening the story (or showing it again on the phone) starts at its end
  useEffect(toEnd, [shown])
  // a new action of the player moves once to its top; the narration then grows below without moving the
  // text the player is reading; "to the end" is a button
  const started = live?.text ?? null
  useEffect(() => {
    const node = scroller.current
    if (node && liveEntry.current) node.scrollTop = liveEntry.current.offsetTop
    measure()
  }, [started])
  // new text below changes how far the end is, without any scrolling
  const content = `${entries.length}:${live?.narration.length ?? 0}:${live?.roll ? 1 : 0}`
  useEffect(measure, [content])

  return (
    <div className="relative flex min-h-0 grow flex-col">
      {/* focusable, so keyboard users can scroll back through the story */}
      <div
        ref={scroller}
        role="region"
        aria-label={t('adventure.storySoFar')}
        tabIndex={0}
        onScroll={measure}
        className="relative flex min-h-0 grow flex-col gap-4 overflow-y-auto pe-1"
      >
        <ol className="flex flex-col gap-4">
          {entries.map((entry) => {
            const npcTurn = byNpcEntry.get(entry.id)
            const turn = npcTurn ? undefined : byEntry.get(entry.id)
            const roll = turn && rollOfTurn(turn)
            const attacks = npcTurn
              ? [...(npcTurn.npc_turns?.readied_attacks ?? []), ...(npcTurn.npc_turns?.attacks ?? [])]
              : [
                  ...(turn?.opportunity_attacks ?? []),
                  ...(turn?.attacks ?? []),
                  // the enemies' prose may be missing (failed or nobody to narrate); their rolls still count
                  ...(turn?.npc_turns && !turn.npc_turns.entry_id
                    ? [...turn.npc_turns.readied_attacks, ...turn.npc_turns.attacks]
                    : []),
                ]
            // §14.1: the fight's start goes with the player's narration, or with the enemies' turn when they were faster
            const started = turn ?? (npcTurn?.outpaced ? npcTurn : undefined)
            return (
              <li key={entry.id} className="flex flex-col gap-3">
                {started?.initiative && (
                  <InitiativeCard initiative={started.initiative} outpaced={!!started.outpaced} nameOf={nameOf} />
                )}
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
                {turn?.readied && <p className="font-ui text-sm text-text-muted">{t('adventure.initiative.readied', { trigger: turn.readied.trigger })}</p>}
                {turn?.spell && <SpellLine spell={turn.spell} />}
                {turn && <ChangeSummary campaignId={campaignId} turn={turn} nameOf={nameOf} />}
              </li>
            )
          })}
          {/* an outpaced turn whose enemy prose failed has no entry at all */}
          {turns
            .filter((turn) => turn.outpaced && !turn.npc_turns?.entry_id)
            .map((turn) => (
              <li key={turn.id} className="flex flex-col gap-3">
                {turn.initiative && <InitiativeCard initiative={turn.initiative} outpaced nameOf={nameOf} />}
                {(turn.npc_turns?.attacks ?? []).map((attack, index) => (
                  <AttackCard key={index} attack={attack} nameOf={nameOf} />
                ))}
              </li>
            ))}
          {live && (
            <LiveEntry
              live={live}
              language={language}
              entry={liveEntry}
              rollHidden={thrown !== null && thrown.roll === live.roll && !thrown.landed}
            />
          )}
        </ol>
      </div>
      {thrown && !thrown.dismissed && (
        <DiceRoll
          key={thrown.count}
          die={thrown.roll.die}
          check={thrown.roll}
          degree={thrown.roll.outcome}
          onLanded={landDie}
          onDismiss={dismissDie}
        />
      )}
      {!atEnd && (
        <Button variant="secondary" onClick={toEnd} className="absolute end-4 bottom-2 shadow-raised">
          {t('adventure.toEnd')}
        </Button>
      )}
    </div>
  )
}

interface LiveEntryProps {
  live: LiveTurn
  language: string
  entry: RefObject<HTMLLIElement>
  /** While the thrown die is still rolling, so the card does not give its result away. */
  rollHidden: boolean
}

function LiveEntry({ live, language, entry, rollHidden }: LiveEntryProps) {
  const { t } = useTranslation()
  const shown = paragraphs(live.narration)
  return (
    <li ref={entry} className="flex flex-col gap-3" aria-busy="true">
      <div className="ms-auto max-w-prose rounded-lg border-s-4 border-accent-action bg-surface-raised px-4 py-2 font-ui">
        <span className="block text-xs text-text-muted">{t('adventure.you')}</span>
        <p className="whitespace-pre-line">{live.text}</p>
      </div>
      {live.roll && (
        // in the DOM (and read out) at once, shown once the die rests
        <div className={rollHidden ? 'opacity-0' : 'dice-roll-reveal'}>
          <RollCard roll={rollOfEvent(live.roll)} />
        </div>
      )}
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
