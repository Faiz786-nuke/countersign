import { useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'

/** These only change when the server is redeployed. */
const FIXED = new Set<unknown>(['model', 'rule-fields'])

/** After a change, everything on screen may be out of date: lists, counts, results and history all read each other. */
export function useRefresh() {
  const queries = useQueryClient()
  return useCallback(
    () => void queries.invalidateQueries({ predicate: (query) => !FIXED.has(query.queryKey[0]) }),
    [queries],
  )
}
