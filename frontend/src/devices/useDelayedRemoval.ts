import { useCallback, useEffect, useRef, useState } from 'react'

/** How long a removed photo can still be brought back before the removal is sent. */
export const UNDO_SECONDS = 6

/**
 * Removing with a moment to undo it: nothing is sent until the time is up, so "Undo" only has to forget the
 * request; no photo, reading or decision has to be put back. Removals are sent one after another (each needs
 * the order's newest version), and the ones still waiting are sent at once when the page is left. Closing the
 * tab meanwhile asks first; if it is closed anyway, the photo simply stays.
 */
export function useDelayedRemoval(send: (id: string) => Promise<unknown>, seconds = UNDO_SECONDS) {
  const [waiting, setWaiting] = useState<string[]>([])
  const timers = useRef(new Map<string, ReturnType<typeof setTimeout>>())
  const queue = useRef<Promise<unknown>>(Promise.resolve())
  const latestSend = useRef(send)

  useEffect(() => {
    latestSend.current = send
  }, [send])

  const sendNow = useCallback((id: string) => {
    clearTimeout(timers.current.get(id))
    timers.current.delete(id)
    // a failure shows on the page through the mutation; the next removal still goes
    queue.current = queue.current.then(() => latestSend.current(id)).catch(() => undefined)
  }, [])

  const remove = useCallback(
    (id: string) => {
      if (timers.current.has(id)) return
      setWaiting((list) => [...list, id])
      timers.current.set(
        id,
        setTimeout(() => {
          setWaiting((list) => list.filter((other) => other !== id))
          sendNow(id)
        }, seconds * 1000),
      )
    },
    [seconds, sendNow],
  )

  const undo = useCallback((id: string) => {
    clearTimeout(timers.current.get(id))
    timers.current.delete(id)
    setWaiting((list) => list.filter((other) => other !== id))
  }, [])

  // Leaving the page: what is waiting is sent now, not forgotten.
  useEffect(() => {
    const pending = timers.current
    return () => [...pending.keys()].forEach(sendNow)
  }, [sendNow])

  const anyWaiting = waiting.length > 0
  useEffect(() => {
    if (!anyWaiting) return
    const ask = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', ask)
    return () => window.removeEventListener('beforeunload', ask)
  }, [anyWaiting])

  return { waiting, remove, undo }
}
