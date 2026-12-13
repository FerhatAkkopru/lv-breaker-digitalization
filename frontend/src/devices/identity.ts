import type { Device } from '../api/client'

/**
 * What tells a device apart from the others once it is known: the fields its type marks as identity (for a
 * breaker the MLFB and the ID number, ID first), each shown only when it is decided (read reliably or
 * confirmed), never a guess that still waits for a person.
 */
export function deviceIdentity(device: Device): string[] {
  return device.fields
    .filter((field) => field.identity && field.status !== 'needs_review' && field.value)
    .sort((a, b) => Number(b.name === 'id_no') - Number(a.name === 'id_no'))
    .map((field) => field.value!)
}
