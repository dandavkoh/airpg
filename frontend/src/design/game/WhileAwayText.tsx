import { useTranslation } from 'react-i18next'

interface WhileAwayTextProps {
  /** The `while-away` entry's content: the backend's JSON (`WhileAway`), not free text. */
  content: string
  place: string
  /** Names of characters by id, from the world news. */
  names: Record<string, string>
}

interface Report {
  minutes: number
  left: string[]
  arrived: string[]
}

const parse = (content: string): Report | null => {
  try {
    const raw = JSON.parse(content) as Partial<Report>
    return typeof raw.minutes === 'number' ? { minutes: raw.minutes, left: raw.left ?? [], arrived: raw.arrived ?? [] } : null
  } catch {
    return null
  }
}

/** FP-028: "while you were away" as one sentence; names come by id, the list and numbers via `Intl`. */
export function WhileAwayText({ content, place, names }: WhileAwayTextProps) {
  const { t, i18n } = useTranslation()
  const language = i18n.language
  const report = parse(content)
  if (!report) return null
  const list = (ids: string[]) => new Intl.ListFormat(language, { type: 'conjunction' }).format(ids.map((id) => names[id] ?? id))
  const duration = new Intl.NumberFormat(language, { style: 'unit', unit: 'minute', unitDisplay: 'long' }).format(report.minutes)
  const values = { place, duration, left: list(report.left), arrived: list(report.arrived) }
  const key =
    report.left.length > 0 && report.arrived.length > 0
      ? 'both'
      : report.left.length > 0
        ? 'left'
        : report.arrived.length > 0
          ? 'arrived'
          : 'none'
  return <>{t(`whileAway.${key}`, values)}</>
}
