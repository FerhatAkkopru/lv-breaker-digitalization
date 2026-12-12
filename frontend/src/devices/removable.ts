import type { Device, Panel } from '../api/client'

/**
 * Why a device cannot be removed now, in words; null when it can. The backend checks the same rules:
 * an approved device is someone's checked work (reopen it first), and a busy one may still get results.
 */
export function removeBlocker(device: Device): string | null {
  if (device.status === 'approved') return 'Reopen it first: it is approved'
  if (device.photos.some((photo) => photo.status === 'pending') || device.second_opinion_pending) {
    return 'Wait until its photos are read'
  }
  return null
}

/** The same for a panel: it goes with all its devices or not at all. */
export function panelRemoveBlocker(panel: Panel): string | null {
  if (panel.devices.some((device) => device.status === 'approved')) return 'Reopen its approved breakers first'
  if (panel.devices.some((device) => removeBlocker(device) !== null)) return 'Wait until its photos are read'
  return null
}
