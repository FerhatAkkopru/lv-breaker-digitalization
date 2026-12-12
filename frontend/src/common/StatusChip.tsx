import type { ReactNode } from 'react'

export type Tone = 'neutral' | 'success' | 'information' | 'warning' | 'danger'

/**
 * A quiet status label: a coloured dot and text. Orange (warning) is kept for one meaning only,
 * "waiting for your decision", so it stands out wherever it appears.
 */
export default function StatusChip({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span className={`chip chip--${tone}`}>
      <span className="chip__dot" aria-hidden="true" />
      {children}
    </span>
  )
}
