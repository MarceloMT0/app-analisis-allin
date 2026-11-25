import { useMemo, useRef, useState, type KeyboardEvent, type RefObject } from 'react';
import { number } from './api';
import { costFormatter } from './analysisCost';
import {
  evolutionLinePaths,
  plotEvolution,
  type EvolutionPlotPoint,
} from './analysisEvolutionPlot';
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
export const money = costFormatter(2, 'Sin precios disponibles');
const longMonth = new Intl.DateTimeFormat('es-PE', {
  month: 'long',
  year: 'numeric',
  timeZone: 'UTC',
});
const shortMonth = new Intl.DateTimeFormat('es-PE', {
  month: 'short',
  year: '2-digit',
  timeZone: 'UTC',
});
const monthLabel = (month: string, short = false) =>
  (short ? shortMonth : longMonth).format(new Date(month + '-01T00:00:00Z'));

type Month = Summary['evolution'][number];

function EvolutionStatus({ point, cost }: { point: Month; cost: boolean }) {
  return (
    <div className="dashboard-point" role="status">
      <strong>{monthLabel(point.month)}</strong> ·{' '}
      {cost ? money(point.estimated_cost) : number(point.outputs) + ' movimientos'}
      {cost && point.unpriced_outputs > 0 && (
        <small>Parcial · {point.unpriced_outputs} sin precio</small>
      )}
    </div>
  );
}

function EvolutionLine({ points }: { points: EvolutionPlotPoint[] }) {
  return (
    <svg viewBox="0 0 1000 170" preserveAspectRatio="none" aria-hidden="true">
      {evolutionLinePaths(points).map((d, i) => (
        <path key={i} d={d} />
      ))}
      {points.map(({ datum, x, y }) =>
        y === null ? null : <circle key={datum.month} cx={x} cy={y} r="4" />,
      )}
    </svg>
  );
}

function moveMonthFocus(event: KeyboardEvent<HTMLButtonElement>, index: number, length: number) {
  if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
  event.preventDefault();
  const next = Math.max(0, Math.min(length - 1, index + (event.key === 'ArrowRight' ? 1 : -1)));
  event.currentTarget.parentElement?.querySelectorAll('button')[next]?.focus();
}

function EvolutionMonth({
  point,
  index,
  length,
  cost,
  activate,
  touchMonth,
  open,
}: {
  point: EvolutionPlotPoint<Month>;
  index: number;
  length: number;
  cost: boolean;
  activate: () => void;
  touchMonth: RefObject<string | null>;
  open: (month: string) => void;
}) {
  const { month, estimated_cost, outputs } = point.datum;
  const label = monthLabel(month);
  return (
    <button
      onFocus={activate}
      onPointerEnter={activate}
      onPointerDown={(event) => {
        if (event.pointerType === 'touch' && touchMonth.current !== month) {
          touchMonth.current = month;
          activate();
          event.currentTarget.dataset.preview = 'true';
        } else delete event.currentTarget.dataset.preview;
      }}
      onClick={(event) => {
        if (event.currentTarget.dataset.preview) {
          delete event.currentTarget.dataset.preview;
          return;
        }
        open(month);
      }}
      aria-label={`${label}: ${cost ? money(estimated_cost) : outputs + ' movimientos'}`}
      title={label}
      onKeyDown={(event) => moveMonthFocus(event, index, length)}
    >
      <span style={{ height: `${point.height}%` }} />
      {length <= 24 && <small>{monthLabel(month, true)}</small>}
    </button>
  );
}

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
  const points = useMemo(() => plotEvolution(data, metric), [data, metric]);
  const point = data[Math.min(active, data.length - 1)];
  if (!point) return <p>Sin movimientos en este período.</p>;
  const cost = metric === 'cost';
  return (
    <div className="dashboard-evolution">
      <EvolutionStatus point={point} cost={cost} />
      <div className={'dashboard-plot ' + view}>
        {view === 'line' && <EvolutionLine points={points} />}
        {points.map((month, index) => (
          <EvolutionMonth
            key={month.datum.month}
            point={month}
            index={index}
            length={points.length}
            cost={cost}
            activate={() => setActive(index)}
            touchMonth={touchMonth}
            open={open}
          />
        ))}
      </div>
    </div>
  );
}
