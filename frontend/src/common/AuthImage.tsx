import { useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useSession } from '../session/session'
import { holdObjectUrl, objectUrlFor } from './objectUrls'

interface Props {
  src: string
  alt: string
  className?: string
}

/**
 * An image from the API. It is fetched with the sign-in header and shown through a temporary blob:
 * address (objectUrls.ts), released when the image leaves the screen. The downloaded image is kept by the query cache
 * for a few minutes, so a photo shown as a thumbnail, on its card and in the viewer is fetched once.
 */
export default function AuthImage({ src, alt, className }: Props) {
  const { api } = useSession()
  const image = useQuery({
    queryKey: ['image', src],
    queryFn: () => api!.fetchImage(src),
    enabled: api !== null,
    staleTime: Infinity, // a stored photo never changes: a new photo has a new address
    gcTime: 5 * 60_000,
    retry: 1,
  })
  const blob = image.data
  const objectUrl = blob ? objectUrlFor(blob) : null
  useEffect(() => (blob ? holdObjectUrl(blob) : undefined), [blob])

  if (image.isError) return <div className={`image-placeholder ${className ?? ''}`}>Image not available</div>
  if (!objectUrl) return <div className={`image-placeholder ${className ?? ''}`} aria-busy="true" />
  return <img src={objectUrl} alt={alt} className={className} />
}
