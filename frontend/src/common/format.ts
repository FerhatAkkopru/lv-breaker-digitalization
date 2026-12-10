const timeFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'short', timeStyle: 'short' })

/** The backend sends UTC; the screen shows the user's local time. */
export function localTime(iso: string | null | undefined): string {
  return iso ? timeFormat.format(new Date(iso)) : ''
}
