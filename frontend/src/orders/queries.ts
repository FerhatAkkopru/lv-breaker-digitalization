import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { Api, DeviceCriteria, NewOrder, Order, Versioned } from '../api/client'
import { useSession } from '../session/session'

// One place for the cache keys, so a change can refresh exactly the lists it affects.
export const orderKeys = {
  all: ['orders'] as const,
  list: () => [...orderKeys.all, 'list'] as const,
  detail: (orderNo: string) => [...orderKeys.all, 'detail', orderNo] as const,
}

function useApi() {
  const { api } = useSession()
  if (!api) throw new Error('Not signed in')
  return api
}

export function useOrderList() {
  const api = useApi()
  return useQuery({ queryKey: orderKeys.list(), queryFn: api.listOrders })
}

/** Photos of the order that the reading worker has not finished yet. */
export function photosBeingRead(order: Order | undefined): number {
  if (!order) return 0
  return order.panels.flatMap((panel) => panel.devices).flatMap((device) => device.photos)
    .filter((photo) => photo.status === 'pending').length
}

/** Something the reading worker is still doing for this order: photos to read or an LLM to ask. */
export function workerBusy(order: Order | undefined): boolean {
  if (!order) return false
  const devices = order.panels.flatMap((panel) => panel.devices)
  return photosBeingRead(order) > 0 || devices.some((device) => device.second_opinion_pending)
}

const READING_POLL_MS = 2000

/**
 * One order with the ETag of exactly the version on screen.
 * While the worker is busy with it (photos being read, the LLM being asked) the order is asked for
 * again every 2 s, so readings appear as the worker saves them; then the polling stops by itself.
 */
export function useOrder(orderNo: string, enabled = true) {
  const api = useApi()
  return useQuery({
    queryKey: orderKeys.detail(orderNo),
    queryFn: () => api.getOrder(orderNo),
    enabled,
    refetchInterval: (query) => (workerBusy(query.state.data?.data) ? READING_POLL_MS : false),
  })
}

export function useCreateOrder() {
  const api = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (order: NewOrder) => api.createOrder(order),
    onSuccess: (created) => {
      // The answer already is the whole new order with its ETag: keep it, the detail screen needs no reload.
      queryClient.setQueryData(orderKeys.detail(created.data.order_no), created)
      return queryClient.invalidateQueries({ queryKey: orderKeys.list() })
    },
  })
}

/**
 * Adds a panel to an order that is not on screen: from the new order form, when the order number of a label
 * belongs to an order that exists already. The order is asked for first, so the change carries its current
 * ETag like every other change.
 */
export function useAddPanelToOrder() {
  const api = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (panel: { orderNo: string; number: number; fromLabelPhoto: boolean }) => {
      const current = await api.getOrder(panel.orderNo)
      return api.addPanel(panel.orderNo, current.etag, panel.number, panel.fromLabelPhoto)
    },
    onSuccess: (changed) => {
      queryClient.setQueryData<Versioned<Order>>(orderKeys.detail(changed.data.order_no), changed)
      return queryClient.invalidateQueries({ queryKey: orderKeys.list() })
    },
  })
}

/**
 * Deletes the order on screen (with the ETag it was shown with) and forgets it. `onDeleted` leaves its page
 * first: forgotten while still shown, the order would be asked for again and answer 404.
 */
export function useDeleteOrder(orderNo: string, onDeleted: () => void) {
  const api = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => {
      const onScreen = queryClient.getQueryData<Versioned<Order>>(orderKeys.detail(orderNo))
      if (!onScreen) throw new Error('The order is not loaded yet.')
      return api.deleteOrder(orderNo, onScreen.etag)
    },
    onSuccess: () => {
      onDeleted()
      queryClient.removeQueries({ queryKey: orderKeys.detail(orderNo) })
      return queryClient.invalidateQueries({ queryKey: orderKeys.list() })
    },
  })
}

/**
 * A change to an order. It always sends the ETag of the version currently on screen, so a change
 * decided on an outdated view is refused by the backend (412) instead of overwriting someone else's.
 * The answer is the whole updated order, which replaces the cached one.
 */
export function useOrderChange<Input, Result extends Versioned<Order>>(
  orderNo: string,
  change: (api: Api, etag: string, input: Input) => Promise<Result>,
) {
  const api = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    // A refresh started before this change would answer with the order as it was before it and,
    // arriving after our answer, overwrite the newer version (and its ETag) in the cache. Cancel it.
    onMutate: () => queryClient.cancelQueries({ queryKey: orderKeys.detail(orderNo) }),
    mutationFn: (input: Input) => {
      const onScreen = queryClient.getQueryData<Versioned<Order>>(orderKeys.detail(orderNo))
      if (!onScreen) throw new Error('The order is not loaded yet.')
      return change(api, onScreen.etag, input)
    },
    onSuccess: (result) => {
      queryClient.setQueryData<Versioned<Order>>(orderKeys.detail(orderNo), { data: result.data, etag: result.etag })
      return queryClient.invalidateQueries({ queryKey: orderKeys.list() })
    },
  })
}

/**
 * The history of an order (or of one device in it). Asked for again whenever the order on screen has a
 * new version, so a change shows up in the history as soon as it is saved.
 */
export function useHistory(orderNo: string, version: number | undefined, deviceId?: string, enabled = true) {
  const api = useApi()
  return useQuery({
    queryKey: [...orderKeys.detail(orderNo), 'history', deviceId ?? 'all', version],
    queryFn: () => api.history(orderNo, deviceId),
    enabled: enabled && version !== undefined,
    placeholderData: (previous) => previous, // keep the old list on screen while the new one loads
  })
}

/** Whether the criteria ask for anything: text from 3 characters on, an order, a panel or a device type. */
export function asksForDevices(criteria: DeviceCriteria): boolean {
  return (
    criteria.text.trim().length >= 3 ||
    criteria.orderNo !== undefined ||
    criteria.panel !== undefined ||
    criteria.deviceType !== undefined
  )
}

/** Devices that fit the criteria (brief 4.5): text in an ID, MLFB, serial number or yellow label, in every
 * order or one; a panel of that order; a device type. */
export function useDeviceSearch(criteria: DeviceCriteria) {
  const api = useApi()
  const text = criteria.text.trim()
  const query = { ...criteria, text: text.length >= 3 ? text : '' }
  return useQuery({
    queryKey: ['devices', 'search', query],
    queryFn: () => api.searchDevices(query),
    enabled: asksForDevices(criteria),
    staleTime: 10_000,
  })
}

/** Reads a panel label photo to fill in a form; nothing is stored, so no query needs refreshing. */
export function useReadPanelLabel() {
  const api = useApi()
  return useMutation({ mutationFn: (photo: File) => api.readPanelLabel(photo).then((read) => read.data) })
}
