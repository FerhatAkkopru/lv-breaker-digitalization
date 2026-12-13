import type { Device, DeviceType } from '../api/client'

/** Every device type the backend knows, in the order the "Add" buttons offer them. */
export const DEVICE_TYPE_LABEL: Record<DeviceType, string> = {
  circuit_breaker: 'Circuit breaker',
  current_transformer: 'Current transformer',
  voltage_transformer: 'Voltage transformer',
}

export const DEVICE_TYPES = Object.keys(DEVICE_TYPE_LABEL) as DeviceType[]

/**
 * What a device is called on screen: its type and its number among the devices of that type in its panel,
 * e.g. "Circuit breaker 2" (the backend numbers search results the same way).
 */
export function deviceTitle(panelDevices: Device[], device: Device): string {
  const upTo = panelDevices.slice(0, panelDevices.findIndex((other) => other.id === device.id) + 1)
  const number = upTo.filter((other) => other.device_type === device.device_type).length
  return `${DEVICE_TYPE_LABEL[device.device_type]} ${number}`
}
