import type { LabelValue } from '../api/client'

/**
 * How a field shows a value read from the label while it still holds it: a note when it was read reliably,
 * a warning to check it against the label when not. Nothing once the person has typed something else.
 */
export function readNote(read: LabelValue | null, current: string) {
  if (!read || read.value !== current.trim()) return {}
  if (read.reliable) return { helperText: 'Read from the label photo' }
  const sure = Math.round(read.confidence * 100)
  return {
    className: 'ix-warning',
    warningText: `Read from the label photo (${sure}% sure): check it against the label`,
  }
}
