import type { ThemeManifest } from '../../design/theme/registry'
import './tokens.css'

const journal: ThemeManifest = {
  id: 'journal',
  names: { en: 'Journal', de: 'Tagebuch' },
  effects: { text: 'message', highlight: 'marker', dice: 'dice-phone' },
  loadFonts: () => import('./fonts'),
}

export default journal
