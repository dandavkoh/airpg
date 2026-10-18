/** Narration paragraphs: blank lines separate them (the backend's prose has no other markup). */
export const paragraphs = (text: string): string[] =>
  text
    .split(/\n\s*\n/)
    .map((part) => part.trim())
    .filter(Boolean)

/**
 * Paragraphs of a narration that is still streaming, without the one being written. Screen readers
 * get these, at most one update per paragraph (frontend/AGENTS.md §8).
 */
export const completedParagraphs = (text: string): string[] => {
  const parts = text.split(/\n\s*\n/)
  return parts
    .slice(0, -1)
    .map((part) => part.trim())
    .filter(Boolean)
}
