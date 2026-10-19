import { useSearchParams } from 'react-router'
import { withItemDetails } from '../../lib/itemDialogs'
import { rarityText } from './Rarity'

interface ItemNameProps {
  id: string
  /** Visible text, e.g. "Iron Helm (2)"; it is also the button's name. */
  label: string
  rarity?: string | null
  language: string
  className?: string
}

/** An item's name in its rarity colour; a click opens its details over the current view (`?item=`). */
export function ItemName({ id, label, rarity, language, className = '' }: ItemNameProps) {
  const [, setParams] = useSearchParams()
  return (
    <button
      type="button"
      lang={language}
      onClick={() => setParams((current) => withItemDetails(current, id))}
      className={`min-h-11 text-left underline decoration-dotted underline-offset-4 hover:text-accent-action ${rarityText(rarity)} ${className}`}
    >
      {label}
    </button>
  )
}
