import type { Device } from '../api/client'

/**
 * What tells a breaker apart from the others once it is known: the ID number and the MLFB, each shown
 * only when it is decided (read reliably or confirmed), never a guess that still waits for a person.
 */
export function deviceIdentity(device: Device): string[] {
  return ['id_no', 'mlfb']
    .map((name) => device.fields.find((field) => field.name === name))
    .filter((field) => field !== undefined && field.status !== 'needs_review' && field.value)
    .map((field) => field!.value!)
}
