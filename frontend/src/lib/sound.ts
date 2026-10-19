/** FP-158 (legacy `chat_completion_sound`): a short, soft chime; no sound file, Web Audio only. */
const CHIME_HZ = [660, 880] as const
const NOTE_SECONDS = 0.12
const VOLUME = 0.08

export function playChime(): void {
  try {
    const context = new AudioContext()
    CHIME_HZ.forEach((hz, index) => {
      const start = context.currentTime + index * NOTE_SECONDS
      const tone = context.createOscillator()
      const gain = context.createGain()
      tone.frequency.value = hz
      gain.gain.setValueAtTime(VOLUME, start)
      gain.gain.exponentialRampToValueAtTime(0.001, start + NOTE_SECONDS)
      tone.connect(gain).connect(context.destination)
      tone.start(start)
      tone.stop(start + NOTE_SECONDS)
    })
    setTimeout(() => void context.close(), CHIME_HZ.length * NOTE_SECONDS * 1000 + 100)
  } catch {
    // no audio (blocked, or no Web Audio): the chime is only a nicety
  }
}
