import type { ThemeManifest } from '../../design/theme/registry'
import './tokens.css'

const cyberpunk: ThemeManifest = {
  id: 'cyberpunk',
  names: { en: 'Cyberpunk', de: 'Cyberpunk' },
  effects: { text: 'typewriter', highlight: 'glow-neon', dice: 'dice-digital' },
  loadFonts: () => import('./fonts'),
}

export default cyberpunk
