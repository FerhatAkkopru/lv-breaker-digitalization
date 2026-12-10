import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { NewOrder } from '../api/client'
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
