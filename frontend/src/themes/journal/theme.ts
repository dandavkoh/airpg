import type { ThemeManifest } from '../../design/theme/registry'
import './tokens.css'

const journal: ThemeManifest = {
  id: 'journal',
  names: { en: 'Journal', de: 'Tagebuch' },
  effects: { text: 'message', highlight: 'marker' },
  loadFonts: () => import('./fonts'),
}

export default journal
