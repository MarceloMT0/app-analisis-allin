import { number } from './api';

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
  return (
    <nav className="pagination" aria-label={label}>
      <span>
        {total && offset < total
          ? `${offset + 1}–${Math.min(offset + limit, total)} de ${number(total)}`
          : '0 resultados'}
      </span>
      {(total > limit || offset > 0) && (
        <div>
          <button
            className="button secondary"
            disabled={!offset || busy}
            onClick={() => onChange(Math.max(0, offset - limit))}
          >
            Anterior
          </button>
          <button
            className="button secondary"
            disabled={offset + limit >= total || busy}
            onClick={() => onChange(offset + limit)}
          >
            Siguiente
          </button>
        </div>
      )}
    </nav>
  );
}
