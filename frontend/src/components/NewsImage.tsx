import { useState } from 'react'

export function NewsImage({ src, className }: { src: string | null; className: string }) {
  const [failed, setFailed] = useState(false)
  if (src === null || failed) return null
  return (
    <img
      src={src}
      alt=""
      className={className}
      loading="lazy"
      referrerPolicy="no-referrer"
      onError={() => setFailed(true)}
    />
  )
}
