import { useId } from 'react';
import { BarChart3, LineChart } from 'lucide-react';
import './styles/analysis-card-controls.css';

/** Native radio groups keep arrow-key selection independent from the draggable header. */
export function AnalysisCardControls({
  title,
  metric,
  view,
  onMetric,
  onView,
}: {
  title: string;
  metric: 'outputs' | 'cost';
  view?: 'bars' | 'line';
  onMetric: (metric: 'outputs' | 'cost') => void;
  onView?: (view: 'bars' | 'line') => void;
}) {
  const id = useId();
  return (
    <div className="dashboard-card-controls" onPointerDown={(event) => event.stopPropagation()}>
      <div className="dashboard-choice" role="radiogroup" aria-label={'Métrica de ' + title}>
        {(
          [
            ['outputs', 'Movimientos'],
            ['cost', 'Costo'],
          ] as const
        ).map(([value, label]) => (
          <label key={value}>
            <input
              type="radio"
              name={id + '-metric'}
              value={value}
              checked={metric === value}
              onChange={() => onMetric(value)}
            />
            <span>{label}</span>
          </label>
        ))}
      </div>
      {view && onView && (
        <div
          className="dashboard-choice dashboard-chart-choice"
          role="radiogroup"
          aria-label={'Tipo de gráfico de ' + title}
        >
          {(
            [
              ['bars', 'Barras', BarChart3],
              ['line', 'Líneas', LineChart],
            ] as const
          ).map(([value, label, Icon]) => (
            <label key={value} title={label}>
              <input
                type="radio"
                name={id + '-view'}
                value={value}
                checked={view === value}
                aria-label={label}
                onChange={() => onView(value)}
              />
              <span>
                <Icon size={16} aria-hidden="true" />
              </span>
            </label>
          ))}
        </div>
      )}
    </div>
  );
}
