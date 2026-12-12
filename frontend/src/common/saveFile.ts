/** Hands a file the app fetched to the browser as a download, under the given name. */
export function saveFile(blob: Blob, fileName: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  link.rel = 'noopener'
  document.body.append(link)
  link.click()
  link.remove()
  // Some browsers start reading the file only after the click returns; give them a moment.
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
