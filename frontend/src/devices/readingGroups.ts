import type { Field, Reading } from '../api/client'

/** All readings of one field with the same value, from any source, shown as one card. */
export interface ReadingGroup {
  key: string
  value: string
  readings: Reading[]
  /** Who read this value: OCR, the LLM, or both. Both agreeing is what makes a value trustworthy. */
  sources: Reading['source'][]
  bestConfidence: number | null // from OCR only; the LLM gives no score
  corrected: boolean // the OCR adapter had to change characters to fit the format
  isCurrent: boolean // the value the field has now
}

const SOURCE_ORDER: Reading['source'][] = ['ocr', 'llm']
const bySource = (a: Reading['source'], b: Reading['source']) => SOURCE_ORDER.indexOf(a) - SOURCE_ORDER.indexOf(b)

/**
 * Four photos that read the same ID number become one card that says "4 readings", not four cards, and an
 * LLM answer that matches an OCR reading joins that card; different values become different cards, so a
 * disagreement is visible at a glance. The current value comes first, then the value read most often,
 * then the most confident one.
 */
export function groupReadings(field: Field): ReadingGroup[] {
  const groups = new Map<string, ReadingGroup>()
  for (const reading of field.readings) {
    const group = groups.get(reading.value) ?? {
      key: reading.value,
      value: reading.value,
      readings: [],
      sources: [],
      bestConfidence: null,
      corrected: false,
      isCurrent: reading.value === field.value,
    }
    group.readings.push(reading)
    if (!group.sources.includes(reading.source)) group.sources.push(reading.source)
    if (reading.confidence != null && (group.bestConfidence == null || reading.confidence > group.bestConfidence)) {
      group.bestConfidence = reading.confidence
    }
    group.corrected ||= reading.corrected
    groups.set(reading.value, group)
  }
  for (const group of groups.values()) group.sources.sort(bySource)
  return [...groups.values()].sort(
    (a, b) =>
      Number(b.isCurrent) - Number(a.isCurrent) ||
      b.readings.length - a.readings.length ||
      (b.bestConfidence ?? 0) - (a.bestConfidence ?? 0),
  )
}
