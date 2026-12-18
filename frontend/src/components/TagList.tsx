import { Link } from 'react-router'
import { newsTagUrl } from '../routes.ts'

type Props = {
  tags: readonly string[]
  active?: string
  onSelect?: (tag: string) => void
}

export function TagList({ tags, active = '', onSelect }: Props) {
  if (tags.length === 0) return null
  return (
    <ul className="tag-list" aria-label="Tags">
      {tags.map((tag) => (
        <li key={tag}>
          {onSelect === undefined ? (
            <Link to={newsTagUrl(tag)} className="tag">
              {tag}
            </Link>
          ) : (
            <button type="button" className="tag" aria-pressed={tag === active} onClick={() => onSelect(tag)}>
              {tag}
            </button>
          )}
        </li>
      ))}
    </ul>
  )
}
