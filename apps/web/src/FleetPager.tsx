import { number } from './api';
import { fleetPageState } from './listControls';

export function FleetPager({
  total,
  offset,
  limit,
  busy,
  onChange,
  label,
}: {
  total: number;
  offset: number;
  limit: number;
  busy: boolean;
  onChange: (value: number) => void;
  label: string;
}) {
  const { range, showButtons, previous, next, previousDisabled, nextDisabled } = fleetPageState(
    total,
    offset,
    limit,
    busy,
  );
  return (
    <nav className="pagination" aria-label={label}>
      <span>{range ? `${range[0]}–${range[1]} de ${number(total)}` : '0 resultados'}</span>
      {showButtons && (
        <div>
          <button
            className="button secondary"
            disabled={previousDisabled}
            onClick={() => onChange(previous)}
          >
            Anterior
          </button>
          <button
            className="button secondary"
            disabled={nextDisabled}
            onClick={() => onChange(next)}
          >
            Siguiente
          </button>
        </div>
      )}
    </nav>
  );
}
