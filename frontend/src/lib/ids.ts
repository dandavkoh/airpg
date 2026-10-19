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
