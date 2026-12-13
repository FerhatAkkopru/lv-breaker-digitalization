const timeFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'short', timeStyle: 'short' })

/** The backend sends UTC; the screen shows the user's local time. */
export function localTime(iso: string | null | undefined): string {
  return iso ? timeFormat.format(new Date(iso)) : ''
}

/** The backend records the reading worker's changes under this name (READER in the backend). */
export const READER = 'OCR'

/** Who made the last change, in words: a person's name, or the automatic reading of photos. */
export function changedBy(name: string | null | undefined): string {
  if (!name) return 'unknown'
  return name === READER ? 'photo reading' : name
}
