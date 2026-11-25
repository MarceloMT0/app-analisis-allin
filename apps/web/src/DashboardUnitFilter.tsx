const allUnits = '__all';

export function DashboardUnitFilter({
  value,
  units,
  label = 'Unidad',
  onChange,
}: {
  value: string | undefined;
  units: string[];
  label?: string;
  onChange: (value: string | undefined) => void;
}) {
  const choices = new Set(value === undefined ? units : [value, ...units]);
  return (
    <label>
      {label}
      <select
        aria-label={label}
        value={value ?? allUnits}
        onChange={(e) => onChange(e.target.value === allUnits ? undefined : e.target.value)}
      >
        <option value={allUnits}>Todas las unidades</option>
        {Array.from(choices, (unit) => (
          <option key={unit} value={unit}>
            {unit || 'Sin unidad'}
          </option>
        ))}
      </select>
    </label>
  );
}
