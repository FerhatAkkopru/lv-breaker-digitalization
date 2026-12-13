/**
 * blob: addresses for downloaded images, shared by every component that shows the same image and
 * released a moment after the last one stops showing it. The moment matters in development: React's
 * StrictMode unmounts and mounts every component once more, which must not release a shown image.
 */
interface Entry {
  url: string
  users: number
  timer?: ReturnType<typeof setTimeout>
}

const entries = new Map<Blob, Entry>()
const RELEASE_AFTER_MS = 1000

function entryFor(blob: Blob): Entry {
  let entry = entries.get(blob)
  if (!entry) {
    entry = { url: URL.createObjectURL(blob), users: 0 }
    entries.set(blob, entry)
    releaseLater(blob, entry) // in case no component ever holds it
  }
  return entry
}

function releaseLater(blob: Blob, entry: Entry) {
  clearTimeout(entry.timer)
  entry.timer = setTimeout(() => {
    if (entry.users === 0) {
      URL.revokeObjectURL(entry.url)
      entries.delete(blob)
    }
  }, RELEASE_AFTER_MS)
}

/** The address to render now; call holdObjectUrl from an effect to keep it while it is shown. */
export function objectUrlFor(blob: Blob): string {
  return entryFor(blob).url
}

/** Keeps the address alive until the returned function is called. */
export function holdObjectUrl(blob: Blob): () => void {
  const entry = entryFor(blob)
  entry.users += 1
  clearTimeout(entry.timer)
  return () => {
    entry.users -= 1
    if (entry.users === 0) releaseLater(blob, entry)
  }
}
