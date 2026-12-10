import { useEffect, useState } from 'react'
import { useSession } from '../session/session'

interface Props {
  src: string
  alt: string
  className?: string
}

/**
 * An image from the API. It is fetched with the sign-in header and shown through a temporary
 * blob: address, which is released when the image leaves the screen. The backend marks photos as
 * cacheable for a day, so showing the same photo again does not download it again.
 */
export default function AuthImage({ src, alt, className }: Props) {
  const { api } = useSession()
  const [objectUrl, setObjectUrl] = useState<string | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    if (!api) return
    let url: string | null = null
    let cancelled = false
    api
      .fetchImage(src)
      .then((blob) => {
        if (cancelled) return
        url = URL.createObjectURL(blob)
        setObjectUrl(url)
      })
      .catch(() => {
        if (!cancelled) setFailed(true)
      })
    return () => {
      cancelled = true
      if (url) URL.revokeObjectURL(url)
    }
  }, [api, src])

  if (failed) return <div className={`image-placeholder ${className ?? ''}`}>Image not available</div>
  if (!objectUrl) return <div className={`image-placeholder ${className ?? ''}`} aria-busy="true" />
  return <img src={objectUrl} alt={alt} className={className} />
}
