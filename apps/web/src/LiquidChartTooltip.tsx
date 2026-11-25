import {
  formatLiquidChartNumber,
  liquidChartSeries,
  type LiquidChartPoint,
} from './liquidChartGeometry';

function chartValue(value: number | null, index: number, daily: boolean, unit: string) {
  if (value !== null) return `${formatLiquidChartNumber(value)} ${unit}`;
  if (index !== 0) return 'Referencia insuficiente';
  return daily ? 'Cantidad por revisar' : 'Sin tasa comparable';
}

export function LiquidChartTooltip({
  id,
  point,
  padron,
  daily,
  unit,
  align,
}: {
  id: string;
  point: LiquidChartPoint;
  padron: string;
  daily: boolean;
  unit: string;
  align: 'right' | 'left';
}) {
  return (
    <div
      id={id}
      role="tooltip"
      onPointerDown={(event) => event.preventDefault()}
      className={`liquid-chart-tip align-${align}`}
    >
      <strong>{point.title}</strong>
      {point.detail && <small>{point.detail}</small>}
      <dl>
        {liquidChartSeries.map(({ name, color }, index) => (
          <div key={name}>
            <dt>
              <i style={{ background: color }} aria-hidden="true" />
              {index === 0 ? `Padrón ${padron}` : `Prom. ${name.toLowerCase()}`}
            </dt>
            <dd>{chartValue(point.values[index], index, daily, unit)}</dd>
          </div>
        ))}
      </dl>
      {point.caption && <p>{point.caption}</p>}
      {point.window && <small>{point.window}</small>}
      {!!point.issues?.length && <p className="liquid-excess">{point.issues.join(' · ')}</p>}
    </div>
  );
}
