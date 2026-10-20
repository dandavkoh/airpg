const MAX_ID_LENGTH = 64

/** A profile id from its name ("Grüne Täler" → "grune-taler"); the backend checks the format and refuses taken ids (409). */
export const profileIdOf = (name: string): string =>
  name
    .normalize('NFKD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, MAX_ID_LENGTH)

/**
 * A random UUID v4. `crypto.randomUUID` exists only in secure contexts (HTTPS, localhost), so a LAN
 * install over plain HTTP builds it from `crypto.getRandomValues`, which works everywhere.
 */
export const randomId = (): string => {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = ((bytes[6] ?? 0) & 0x0f) | 0x40 // version 4
  bytes[8] = ((bytes[8] ?? 0) & 0x3f) | 0x80 // RFC 4122 variant
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}
