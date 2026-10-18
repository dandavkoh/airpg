import type { ThemeManifest } from '../../design/theme/registry'
import './tokens.css'

const fantasy: ThemeManifest = {
  id: 'fantasy',
  names: { en: 'Fantasy', de: 'Fantasy' },
  effects: { text: 'ink', highlight: 'glow-arcane', dice: 'dice-ink' },
  loadFonts: () => import('./fonts'),
}

export default fantasy
