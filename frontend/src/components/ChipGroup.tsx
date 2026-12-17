type Props<T extends string | number> = {
  label: string
  options: readonly T[]
  value: T
  onChange: (value: T) => void
  formatOption?: (value: T) => string
}

export function ChipGroup<T extends string | number>({
  label,
  options,
  value,
  onChange,
  formatOption = String,
}: Props<T>) {
  return (
    <div className="chip-group" role="group" aria-label={label}>
      <span className="chip-group-label">{label}</span>
      {options.map((option) => (
        <button
          key={option}
          type="button"
          className="chip"
          aria-pressed={option === value}
          onClick={() => onChange(option)}
        >
          {formatOption(option)}
        </button>
      ))}
    </div>
  )
}
