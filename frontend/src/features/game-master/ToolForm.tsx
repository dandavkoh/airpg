import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useAdminTool, type ToolBody } from '../../api/queries/gameMaster'
import { NumberField } from '../../design/forms/NumberField'
import { SelectField } from '../../design/forms/SelectField'
import { Button } from '../../design/primitives/Button'
import { ErrorState } from '../../design/primitives/ErrorState'
import { Field } from '../../design/primitives/Field'
import { Panel } from '../../design/primitives/Panel'
import { useToast } from '../../design/primitives/useToast'
import { fieldMessages } from '../../lib/fieldErrors'

type ToolType = ToolBody['type']
type Input = 'actor' | 'anyActor' | 'amount' | 'level' | 'need' | 'value' | 'location' | 'minutes' | 'minutesAgo' | 'from' | 'to' | 'thing' | 'holder' | 'item'

/** FP-162: the inputs each tool needs, in order (legacy slash command arguments). */
const TOOLS: Record<ToolType, readonly Input[]> = {
  award_xp: ['amount', 'anyActor'],
  heal: ['anyActor'],
  kill: ['actor'],
  incapacitate: ['actor'],
  set_level: ['level', 'anyActor'],
  set_need: ['need', 'value', 'anyActor'],
  refill_needs: ['anyActor'],
  teleport: ['location'],
  teleport_thing: ['thing', 'holder'],
  advance_time: ['minutes'],
  import_item: ['item', 'anyActor'],
  set_last_seen: ['minutesAgo'],
  respec_skills: ['anyActor'],
  respec_abilities: ['from', 'to', 'anyActor'],
}

interface ToolFormProps {
  campaignId: string
  /** Player first, then every NPC. */
  people: readonly { id: string; name: string }[]
  places: readonly { id: string; name: string }[]
  needs: readonly { id: string; name: string }[]
  language: string
}

type Values = Partial<Record<Input, string>>

/** Builds the tool's body; numbers and JSON are read here, the backend checks every value (422). */
function bodyOf(type: ToolType, v: Values): ToolBody {
  const num = (key: Input) => Number(v[key] ?? 0)
  const actor = v.anyActor || null
  const body: Record<string, unknown> = { type }
  for (const input of TOOLS[type]) {
    if (input === 'anyActor') body.actor_id = actor
    if (input === 'actor') body.actor_id = v.actor ?? ''
    if (input === 'amount') body.amount = num('amount')
    if (input === 'level') body.level = num('level')
    if (input === 'need') body.bar_id = v.need ?? ''
    if (input === 'value') body.value = num('value')
    if (input === 'location') body.location_id = v.location ?? ''
    if (input === 'minutes') body.minutes = num('minutes')
    if (input === 'minutesAgo') body.minutes_ago = num('minutesAgo')
    if (input === 'from') body.from_level = num('from')
    if (input === 'to') body.to_level = v.to ? num('to') : null
    if (input === 'thing') body.thing_id = v.thing ?? ''
    if (input === 'holder') {
      const [kind = 'location', id = ''] = (v.holder ?? '').split(':', 2)
      body.target = { kind, id }
    }
    if (input === 'item') body.thing = JSON.parse(v.item ?? '{}') as unknown
  }
  return body as unknown as ToolBody
}

/** FP-162 (legacy cheats): every game master tool as a form; the scene and views refresh afterwards. */
export function ToolForm({ campaignId, people, places, needs, language }: ToolFormProps) {
  const { t } = useTranslation()
  const toast = useToast()
  const run = useAdminTool(campaignId)
  const [type, setType] = useState<ToolType>('award_xp')
  const [values, setValues] = useState<Values>({})
  const [badJson, setBadJson] = useState(false)
  const errors = fieldMessages(run.error, t)
  const set = (key: Input) => (value: string) => setValues((current) => ({ ...current, [key]: value }))
  const options = (list: readonly { id: string; name: string }[]) => list.map((p) => ({ value: p.id, label: p.name }))
  const field = (input: Input) => {
    const label = t(`gm.tools.inputs.${input}`)
    const value = values[input] ?? ''
    switch (input) {
      case 'anyActor':
      case 'actor':
        return (
          <SelectField
            key={input}
            label={label}
            value={value}
            onChange={set(input)}
            options={[...(input === 'anyActor' ? [{ value: '', label: t('gm.tools.player') }] : [{ value: '', label: t('gm.tools.choose') }]), ...options(people)]}
            lang={language}
            error={errors.actor_id}
          />
        )
      case 'need':
        return <SelectField key={input} label={label} value={value} onChange={set(input)} options={[{ value: '', label: t('gm.tools.choose') }, ...options(needs)]} lang={language} error={errors.bar_id} />
      case 'location':
        return <SelectField key={input} label={label} value={value} onChange={set(input)} options={[{ value: '', label: t('gm.tools.choose') }, ...options(places)]} lang={language} error={errors.location_id} />
      case 'thing':
      case 'holder':
        return <Field key={input} label={label} hint={t(`gm.tools.hints.${input}`)} value={value} onChange={set(input)} />
      case 'item':
        return <Field key={input} label={label} hint={t('gm.tools.hints.item')} value={value} onChange={set(input)} multiline error={errors.thing} />
      default:
        return <NumberField key={input} label={label} value={value === '' ? null : Number(value)} nullable onChange={(n) => set(input)(n === null ? '' : String(n))} />
    }
  }
  const submit = () => {
    if (run.isPending) return
    let body: ToolBody
    try {
      body = bodyOf(type, values)
    } catch {
      setBadJson(true)
      return
    }
    setBadJson(false)
    run.mutate(body, { onSuccess: () => toast({ message: t('gm.tools.done', { tool: t(`gm.tools.names.${type}`) }), tone: 'success' }) })
  }
  return (
    <Panel heading={t('gm.tools.title')}>
      <form
        noValidate
        className="flex flex-col gap-3"
        onSubmit={(event) => {
          event.preventDefault()
          submit()
        }}
      >
        <SelectField
          label={t('gm.tools.tool')}
          value={type}
          onChange={(next) => {
            setType(next as ToolType)
            run.reset()
          }}
          options={(Object.keys(TOOLS) as ToolType[]).map((tool) => ({ value: tool, label: t(`gm.tools.names.${tool}`) }))}
        />
        <div className="grid gap-3 md:grid-cols-2">{TOOLS[type].map(field)}</div>
        {badJson && (
          <p role="alert" className="text-status-danger">
            {t('gm.tools.badJson')}
          </p>
        )}
        {run.isError && Object.keys(errors).length === 0 && <ErrorState error={run.error} />}
        <div>
          <Button type="submit" aria-disabled={run.isPending}>
            {t('gm.tools.run')}
          </Button>
        </div>
      </form>
    </Panel>
  )
}
