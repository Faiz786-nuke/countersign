import { useQuery } from '@tanstack/react-query'
import { api } from './api'

/**
 * False for someone looking around the public demo. The server refuses their changes whatever this says. It is only here
 * so that the page does not offer buttons that would fail.
 */
export function useCanChange(): boolean {
  const { data } = useQuery({ queryKey: ['me'], queryFn: api.me, staleTime: Infinity })
  return data?.can_change !== false
}
