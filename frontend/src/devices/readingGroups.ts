import type { Field, Reading } from '../api/client'

/** All readings of one field that came from the same source with the same value, shown as one card. */
export interface ReadingGroup {
  key: string
  source: Reading['source']
  value: string
  readings: Reading[]
  bestConfidence: number | null // null for the LLM, which gives no score
  corrected: boolean // the OCR adapter had to change characters to fit the format
  isCurrent: boolean // the value the field has now
}

/**
 * Four photos that read the same ID number become one card that says "4 readings", not four cards;
 * different values become different cards, so a disagreement is visible at a glance.
 * The current value comes first, then the value read most often, then the most confident one.
 */
export function groupReadings(field: Field): ReadingGroup[] {
  const groups = new Map<string, ReadingGroup>()
  for (const reading of field.readings) {
    const key = `${reading.source}:${reading.value}`
    const group = groups.get(key) ?? {
      key,
      source: reading.source,
      value: reading.value,
      readings: [],
      bestConfidence: null,
      corrected: false,
      isCurrent: reading.value === field.value,
    }
    group.readings.push(reading)
    if (reading.confidence != null && (group.bestConfidence == null || reading.confidence > group.bestConfidence)) {
      group.bestConfidence = reading.confidence
    }
    group.corrected ||= reading.corrected
    groups.set(key, group)
  }
  return [...groups.values()].sort(
    (a, b) =>
      Number(b.isCurrent) - Number(a.isCurrent) ||
      b.readings.length - a.readings.length ||
      (b.bestConfidence ?? 0) - (a.bestConfidence ?? 0),
  )
}
