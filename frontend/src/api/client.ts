// The only place that talks to the backend. Screens call the functions returned by createApi();
// they never build URLs or headers themselves.
//
// - Every request carries the demo sign-in header of the current user.
// - Every error answer has the backend's ErrorResponse shape and becomes an ApiError,
//   so a screen can react to error.code (e.g. "concurrent_modification") instead of parsing text.
// - Types come from the backend's OpenAPI schema (src/api/schema.d.ts, `npm run api:types`),
//   so a renamed field breaks the build instead of the running screen.

import type { components } from './schema'

type Schemas = components['schemas']
export type ErrorBody = Schemas['ErrorResponse']
export type Me = Schemas['MeResponse']
export type Order = Schemas['OrderResponse']
export type OrderSummary = Schemas['OrderSummaryResponse']
export type NewOrder = Schemas['CreateOrderRequest']
export type OrderDetails = Schemas['EditOrderRequest']
export type Panel = Schemas['PanelResponse']
export type Device = Schemas['DeviceResponse']
export type DeviceType = Schemas['DeviceType']
export type Photo = Schemas['PhotoResponse']
export type Field = Schemas['FieldResponse']
export type Reading = Schemas['ReadingResponse']
export type DeviceWarning = Schemas['DeviceWarningResponse']
export type DeviceMatch = Schemas['DeviceMatchResponse']
export type DeviceCriteria = { text: string; orderNo?: string; panel?: number; deviceType?: DeviceType }
export type HistoryEntry = Schemas['HistoryEntryResponse']
export type PanelLabel = Schemas['PanelLabelResponse']
export type LabelValue = Schemas['LabelValueResponse']
type CreatedDevice = Schemas['CreatedDeviceResponse']
type ConfirmField = Schemas['ConfirmFieldRequest']

/** Details of a 412: who changed the order after this screen loaded it. */
export interface ConflictDetails {
  changed_by: string | null
  changed_at: string | null
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: ErrorBody['details']

  constructor(status: number, body: ErrorBody) {
    super(body.message)
    this.name = 'ApiError'
    this.status = status
    this.code = body.error
    this.details = body.details
  }
}

export type ReportFormat = 'pdf' | 'xlsx'

export interface ReportFile {
  blob: Blob
  fileName: string
  draft: boolean
}

/** An answer about an order comes with its version; a change must send it back (If-Match). */
export interface Versioned<T> {
  data: T
  etag: string
}

interface RequestOptions {
  body?: unknown
  ifMatch?: string
}

async function readError(response: Response): Promise<ApiError> {
  try {
    return new ApiError(response.status, (await response.json()) as ErrorBody)
  } catch {
    // Not our JSON shape, e.g. the proxy could not reach the backend.
    return new ApiError(response.status, {
      error: 'unreachable',
      message: `The server answered ${response.status}. Is the backend running?`,
    })
  }
}

const orderPath = (orderNo: string) => `/api/orders/${encodeURIComponent(orderNo)}`

export function createApi(user: string) {
  async function request<T>(method: string, path: string, options: RequestOptions = {}): Promise<Versioned<T>> {
    const headers = new Headers({ Authorization: `Demo ${user}`, Accept: 'application/json' })
    if (options.ifMatch) headers.set('If-Match', options.ifMatch)
    const isForm = options.body instanceof FormData
    // For a form the browser sets the multipart Content-Type itself, with its boundary.
    if (options.body !== undefined && !isForm) headers.set('Content-Type', 'application/json')

    let response: Response
    try {
      response = await fetch(path, {
        method,
        headers,
        body: options.body === undefined ? undefined : isForm ? (options.body as FormData) : JSON.stringify(options.body),
      })
    } catch {
      throw new ApiError(0, { error: 'unreachable', message: 'The server cannot be reached.' })
    }
    if (!response.ok) throw await readError(response)
    if (response.status === 204) return { data: undefined as T, etag: '' } // nothing left to show, e.g. deleted
    return { data: (await response.json()) as T, etag: response.headers.get('ETag') ?? '' }
  }

  return {
    /** Who the sign-in header belongs to; fails with 401 for an unknown name. */
    me: async () => (await request<Me>('GET', '/api/me')).data,

    listOrders: async () => (await request<OrderSummary[]>('GET', '/api/orders')).data,

    /** Devices in every order whose ID number, MLFB, serial number or yellow label contains the text (3 characters at least). */
    /** Devices in every order that fit all the criteria given (text from 3 characters on), with their values. */
    searchDevices: async (criteria: DeviceCriteria) => {
      const params = new URLSearchParams()
      if (criteria.text) params.set('q', criteria.text)
      if (criteria.orderNo) params.set('order_no', criteria.orderNo)
      if (criteria.panel !== undefined) params.set('panel', String(criteria.panel))
      if (criteria.deviceType) params.set('device_type', criteria.deviceType)
      return (await request<DeviceMatch[]>('GET', `/api/devices?${params}`)).data
    },

    /** Who did what in an order, newest first; one device's lines only when deviceId is given. */
    history: async (orderNo: string, deviceId?: string) =>
      (
        await request<HistoryEntry[]>(
          'GET',
          `${orderPath(orderNo)}/history${deviceId ? `?device_id=${encodeURIComponent(deviceId)}` : ''}`,
        )
      ).data,

    /** A new order comes back whole, with the ETag the next change must send. */
    createOrder: (order: NewOrder) => request<Order>('POST', '/api/orders', { body: order }),

    getOrder: (orderNo: string) => request<Order>('GET', orderPath(orderNo)),

    // Every change below sends the ETag of the order the user is looking at and gets the whole,
    // updated order back with its new ETag.

    /** fromLabelPhoto: the number is the one read from a panel label photo, so the history says so. */
    addPanel: (orderNo: string, etag: string, number: number, fromLabelPhoto = false) =>
      request<Order>('POST', `${orderPath(orderNo)}/panels`, {
        body: { number, from_label_photo: fromLabelPhoto },
        ifMatch: etag,
      }),

    /** Reads the order and panel number from a panel label photo while waiting (a few seconds); stores nothing. */
    readPanelLabel: (photo: File) => {
      const form = new FormData()
      form.append('file', photo)
      return request<PanelLabel>('POST', '/api/panel-labels/read', { body: form })
    },

    /** Removes a panel with its devices, their photos and readings (409 while one is approved or busy). */
    /** Corrects the customer or the cubicle type; the order number cannot change. */
    editOrder: (orderNo: string, etag: string, details: OrderDetails) =>
      request<Order>('PATCH', orderPath(orderNo), { body: details, ifMatch: etag }),

    /**
     * Deletes the order with everything in it, its history too. Refused with 409 while a breaker is approved
     * (order_has_approved_devices) or still being read (device_busy).
     */
    deleteOrder: (orderNo: string, etag: string) => request<void>('DELETE', orderPath(orderNo), { ifMatch: etag }),

    removePanel: (orderNo: string, etag: string, number: number) =>
      request<Order>('DELETE', `${orderPath(orderNo)}/panels/${number}`, { ifMatch: etag }),

    /** Removes a device with its photos and readings (409 while it is approved or busy). */
    removeDevice: (orderNo: string, etag: string, deviceId: string) =>
      request<Order>('DELETE', `${orderPath(orderNo)}/devices/${deviceId}`, { ifMatch: etag }),

    markPanelEmpty: (orderNo: string, etag: string, number: number) =>
      request<Order>('POST', `${orderPath(orderNo)}/panels/${number}/no-devices`, { ifMatch: etag }),

    addDevice: async (orderNo: string, etag: string, panel: number, deviceType: DeviceType) => {
      const created = await request<CreatedDevice>('POST', `${orderPath(orderNo)}/panels/${panel}/devices`, {
        body: { device_type: deviceType },
        ifMatch: etag,
      })
      return { data: created.data.order, etag: created.etag, deviceId: created.data.id }
    },

    /**
     * Uploads photos of one device. The backend stores and queues them and answers at once (202);
     * the reading worker reads them afterwards. `onProgress` gets 0..1 while the files are sent,
     * which fetch() cannot report, so this one request uses XMLHttpRequest.
     */
    uploadPhotos: (
      orderNo: string,
      etag: string,
      deviceId: string,
      files: File[],
      onProgress?: (fraction: number) => void,
      turns?: number[], // per photo, quarter turns clockwise the person gave it on the screen
    ): Promise<Versioned<Order>> =>
      new Promise((resolve, reject) => {
        const form = new FormData()
        files.forEach((file) => form.append('files', file))
        if (turns?.some(Boolean)) turns.forEach((turn) => form.append('turns', String(turn)))
        const xhr = new XMLHttpRequest()
        xhr.open('POST', `${orderPath(orderNo)}/devices/${deviceId}/photos`)
        xhr.setRequestHeader('Authorization', `Demo ${user}`)
        xhr.setRequestHeader('Accept', 'application/json')
        xhr.setRequestHeader('If-Match', etag)
        xhr.upload.onprogress = (event) => {
          if (event.lengthComputable) onProgress?.(event.loaded / event.total)
        }
        xhr.onload = () => {
          const response = new Response(xhr.responseText, { status: xhr.status })
          if (xhr.status >= 200 && xhr.status < 300) {
            resolve({ data: JSON.parse(xhr.responseText) as Order, etag: xhr.getResponseHeader('ETag') ?? '' })
          } else {
            void readError(response).then(reject)
          }
        }
        xhr.onerror = () => reject(new ApiError(0, { error: 'unreachable', message: 'The server cannot be reached.' }))
        xhr.send(form)
      }),

    /** Puts a photo the reader gave up on back in the queue. */
    retryPhoto: (orderNo: string, etag: string, deviceId: string, photoId: string) =>
      request<Order>('POST', `${orderPath(orderNo)}/devices/${deviceId}/photos/${photoId}/retry`, { ifMatch: etag }),

    /** Removes a photo and everything read from it; the fields are decided again without it. */
    removePhoto: (orderNo: string, etag: string, deviceId: string, photoId: string) =>
      request<Order>('DELETE', `${orderPath(orderNo)}/devices/${deviceId}/photos/${photoId}`, { ifMatch: etag }),

    /**
     * A person decides the value of a field. `null` confirms an optional field as empty ("not on the label").
     * A value that does not fit the field's format is refused (422 invalid_format) unless
     * `acceptInvalidFormat` says the person has seen the warning and keeps it anyway.
     */
    confirmField: (
      orderNo: string,
      etag: string,
      deviceId: string,
      fieldName: string,
      value: string | null,
      acceptInvalidFormat = false,
    ) => {
      const body: ConfirmField = { value, accept_invalid_format: acceptInvalidFormat }
      return request<Order>('PUT', `${orderPath(orderNo)}/devices/${deviceId}/fields/${encodeURIComponent(fieldName)}`, {
        body,
        ifMatch: etag,
      })
    },

    /**
     * Takes a person's decision on a field back, e.g. a reading chosen by mistake: the field is decided from
     * its readings again. Refused with 409 field_not_confirmed when no person decided it.
     */
    undoConfirmation: (orderNo: string, etag: string, deviceId: string, fieldName: string) =>
      request<Order>(
        'DELETE',
        `${orderPath(orderNo)}/devices/${deviceId}/fields/${encodeURIComponent(fieldName)}/confirmation`,
        { ifMatch: etag },
      ),

    /** Refused with 409 while a field still needs review or a photo is still being read. */
    approveDevice: (orderNo: string, etag: string, deviceId: string) =>
      request<Order>('POST', `${orderPath(orderNo)}/devices/${deviceId}/approve`, { ifMatch: etag }),

    /**
     * Asks the LLM again about the fields that need review, e.g. after it was busy or unreachable.
     * Takes as long as the LLM needs; the answers, or why there are none, are in the returned order.
     */
    askSecondOpinion: (orderNo: string, etag: string, deviceId: string) =>
      request<Order>('POST', `${orderPath(orderNo)}/devices/${deviceId}/second-opinion`, { ifMatch: etag }),

    /** Back to draft, so its fields and photos can be changed again. */
    reopenDevice: (orderNo: string, etag: string, deviceId: string) =>
      request<Order>('POST', `${orderPath(orderNo)}/devices/${deviceId}/reopen`, { ifMatch: etag }),

    /**
     * A stored photo or a crop of it. Photo addresses need the sign-in header too, which an <img src>
     * cannot send, so the screen fetches the image here and shows it through a blob: address.
     */
    /**
     * The customer's report of an order as a file. Fetched with the sign-in header, which a plain link
     * cannot send; the server names the file (…_PL.pdf, or …_PL_DRAFT.pdf while the order is not ready).
     */
    downloadReport: async (orderNo: string, format: ReportFormat): Promise<ReportFile> => {
      let response: Response
      try {
        response = await fetch(`${orderPath(orderNo)}/report.${format}`, { headers: { Authorization: `Demo ${user}` } })
      } catch {
        throw new ApiError(0, { error: 'unreachable', message: 'The server cannot be reached.' })
      }
      if (!response.ok) throw await readError(response)
      const disposition = response.headers.get('Content-Disposition') ?? ''
      const fileName = /filename="([^"]+)"/.exec(disposition)?.[1] ?? `${orderNo}_PL.${format}`
      return { blob: await response.blob(), fileName, draft: response.headers.get('X-Report-Draft') === 'true' }
    },

    fetchImage: async (path: string): Promise<Blob> => {
      const response = await fetch(path, { headers: { Authorization: `Demo ${user}` } })
      if (!response.ok) throw await readError(response)
      return response.blob()
    },
  }
}

export type Api = ReturnType<typeof createApi>
