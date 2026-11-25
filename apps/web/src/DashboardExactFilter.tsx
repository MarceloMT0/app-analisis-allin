const allValues = '__all';

export function DashboardExactFilter({
  value,
  options,
  label,
  allLabel,
  emptyLabel,
  onChange,
}: {
  value: string | undefined;
  options: string[];
  label: string;
  allLabel: string;
  emptyLabel: string;
  onChange: (value: string | undefined) => void;
}) {
  const choices = new Set(value === undefined ? options : [value, ...options]);
  return (
    <label>
      {label}
      <select
        aria-label={label}
        value={value ?? allValues}
        onChange={(e) => onChange(e.target.value === allValues ? undefined : e.target.value)}
      >
        <option value={allValues}>{allLabel}</option>
        {Array.from(choices, (option) => (
          <option key={option} value={option}>
            {option || emptyLabel}
          </option>
        ))}
      </select>
    </label>
  );
}
