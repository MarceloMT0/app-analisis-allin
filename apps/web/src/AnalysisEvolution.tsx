import { useRef, useState } from 'react';
import { number } from './api';
export type Counts = {
  outputs: number;
  estimated_cost: number | null;
  priced_outputs: number;
  unpriced_outputs: number;
};
export type Summary = {
  kpis: Counts;
  evolution: (Counts & { month: string })[];
  details?: Record<string, number | string | null>;
};
export const money = (n: number | null) =>
  n == null
    ? 'Sin precios disponibles'
    : new Intl.NumberFormat('es-PE', {
        style: 'currency',
        currency: 'PEN',
        maximumFractionDigits: 2,
      }).format(n);
const monthLabel = (month: string, short = false) =>
  new Intl.DateTimeFormat('es-PE', {
    month: short ? 'short' : 'long',
    year: short ? '2-digit' : 'numeric',
    timeZone: 'UTC',
  }).format(new Date(month + '-01T00:00:00Z'));
export function Evolution({
  data,
  metric,
  view,
  open,
}: {
  data: Summary['evolution'];
  metric: string;
  view: string;
  open: (month: string) => void;
}) {
  const [active, setActive] = useState(0);
  const touchMonth = useRef<string | null>(null);
  const max = Math.max(
    1,
    ...data.map((p) => (metric === 'cost' ? p.estimated_cost : p.outputs) || 0),
  );
  const point = data[Math.min(active, data.length - 1)];
  if (!point) return <p>Sin movimientos en este período.</p>;
  const value = (p: Counts) => (metric === 'cost' ? p.estimated_cost : p.outputs);
  const paths: string[] = [];
  let current = '';
  data.forEach((p, i) => {
    const v = value(p);
    if (v == null) {
      if (current) paths.push(current);
      current = '';
    } else
      current +=
        (current ? ' L' : 'M') + `${((i + 0.5) / data.length) * 1000},${160 - (v / max) * 150}`;
  });
  if (current) paths.push(current);
  return (
    <div className="dashboard-evolution">
      <div className="dashboard-point" role="status">
        <strong>{monthLabel(point.month)}</strong> ·{' '}
        {metric === 'cost' ? money(point.estimated_cost) : number(point.outputs) + ' movimientos'}
        {metric === 'cost' && point.unpriced_outputs > 0 && (
          <small>Parcial · {point.unpriced_outputs} sin precio</small>
        )}
      </div>
      <div className={'dashboard-plot ' + view}>
        {view === 'line' && (
          <svg viewBox="0 0 1000 170" preserveAspectRatio="none" aria-hidden="true">
            {paths.map((d, i) => (
              <path key={i} d={d} />
            ))}
            {data.map((p, i) =>
              value(p) == null ? null : (
                <circle
                  key={p.month}
                  cx={((i + 0.5) / data.length) * 1000}
                  cy={160 - (value(p)! / max) * 150}
                  r="4"
                />
              ),
            )}
          </svg>
        )}
        {data.map((p, i) => (
          <button
            key={p.month}
            onFocus={() => setActive(i)}
            onPointerEnter={() => setActive(i)}
            onPointerDown={(event) => {
              if (event.pointerType === 'touch' && touchMonth.current !== p.month) {
                touchMonth.current = p.month;
                setActive(i);
                event.currentTarget.dataset.preview = 'true';
              } else delete event.currentTarget.dataset.preview;
            }}
            onClick={(event) => {
              if (event.currentTarget.dataset.preview) {
                delete event.currentTarget.dataset.preview;
                return;
              }
              open(p.month);
            }}
            aria-label={`${monthLabel(p.month)}: ${metric === 'cost' ? money(p.estimated_cost) : p.outputs + ' movimientos'}`}
            title={monthLabel(p.month)}
            onKeyDown={(e) => {
              if (['ArrowLeft', 'ArrowRight'].includes(e.key)) {
                e.preventDefault();
                const next = Math.max(
                  0,
                  Math.min(data.length - 1, i + (e.key === 'ArrowRight' ? 1 : -1)),
                );
                (
                  e.currentTarget.parentElement?.querySelectorAll('button')[
                    next
                  ] as HTMLButtonElement
                )?.focus();
              }
            }}
          >
            <span
              style={{
                height: value(p) == null ? '0%' : `${Math.max(1, (value(p)! / max) * 100)}%`,
              }}
            />
            {data.length <= 24 && <small>{monthLabel(p.month, true)}</small>}
          </button>
        ))}
      </div>
    </div>
  );
}
