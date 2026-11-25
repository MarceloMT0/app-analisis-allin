import { useState, useEffect, useRef } from 'react';
import { isKilometerUnit, kilometers } from './distanceFormat';
import type { VisualRead, VisualRow } from './ExtendedDashboardCard';

const colors = ['#bc4c23', '#2f806d', '#6683a5', '#ba842a', '#7865a0', '#6b7c4a'];
const names: Record<string, string> = {
  date: 'Fecha',
  start: 'Desde',
  padron: 'Padrón',
  family: 'Familia',
  component: 'Componente',
  system: 'Sistema',
  code: 'Código',
  original_code: 'Código del plan',
  description: 'Descripción',
  quantity: 'Cantidad',
  unit: 'Unidad',
  cost: 'Costo conocido',
  work_order: 'OT',
  condition: 'Condición',
  state: 'Estado',
  remaining: 'Km restantes',
  frequency: 'Referencia km',
  percent: 'Vida consumida %',
  distance: 'Recorrido km',
  days: 'Días',
  label: 'Grupo',
  value: 'Valor',
  n: 'Observaciones',
  low: 'Mínimo',
  q1: 'Q1',
  q3: 'Q3',
  high: 'Máximo',
  x: 'Eje X',
  series: 'Desglose',
  origin: 'Origen',
  maintenance: 'MP',
  reason: 'Motivo',
  resolution: 'Resolución',
  overdue_parts: 'Piezas vencidas',
  needs: 'Necesidades',
  cases: 'Casos',
  reading_date: 'Lectura',
  odometer: 'Acumulado km',
  brand: 'Marca',
  year: 'Año',
  fuel: 'Combustible',
  state_group: 'Estado MP',
  result: 'Resultado',
  completed: 'Realizado',
  observation: 'Observación',
  frequency_source: 'Origen de referencia',
  source: 'Fuente',
  through: 'Actualizado hasta',
  cutoff: 'Corte',
  generated: 'Generado',
  previous: 'Anterior',
  current: 'Actual',
  last_mp: 'Último MP',
  target: 'Objetivo km',
  issue: 'Incidencia',
  kind: 'Tipo',
  plate: 'Placa',
  values: 'Referencias publicadas',
  price_status: 'Precio',
  problem: 'Por resolver',
  support: 'Buses de respaldo',
  ratio: 'Relación',
  incomplete: 'Referencia incompleta',
  multiplicity: 'Episodio',
  evaluated: 'Con checklist',
  compliance: 'Cumplimiento registrado %',
  original_quantity: 'Cantidad del plan',
  case: 'Caso',
  notes: 'Observación',
  preventive: 'Preventivo',
  additional: 'Histórico adicional',
  prepare: 'Preparar',
  buses: 'Buses',
  events: 'Eventos válidos',
  event_buses: 'Buses con eventos',
  months: 'Meses',
  rate: 'Tasa / 100.000 km',
  median_quantity: 'Mediana / evento',
  latest: 'Última salida',
  price: 'Precio / unidad',
  expected: 'Histórico total esperado',
  future_km: 'Km previstos',
  source_padron: 'Padrón de la salida',
  source_unit: 'Unidad de la salida',
  conversion: 'Conversión aplicada',
  source_count: 'Filas netas del evento',
};
const distanceColumns = new Set([
  'remaining',
  'frequency',
  'distance',
  'excess',
  'odometer',
  'target',
  'difference',
  'daily_average',
]);
const cellNumber = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 2 });
const cellPrice = new Intl.NumberFormat('es-PE', {
  style: 'currency',
  currency: 'PEN',
  maximumFractionDigits: 2,
});

function formatNumericCell(value: number, unit: string, column: string) {
  if (isKilometerUnit(unit) || distanceColumns.has(column) || column.endsWith('_km'))
    return kilometers(value);
  return (unit === 'PEN' ? cellPrice : cellNumber).format(value);
}

function formatSeriesCell(values: unknown[], unit: string) {
  return values
    .map((value) => {
      if (typeof value !== 'object' || !value) return formatCell(value, unit);
      const item = value as { label?: unknown; value?: unknown };
      return `${String(item.label || '')}: ${formatCell(item.value, unit)}`;
    })
    .join(' · ');
}

export function formatCell(value: unknown, unit = '', column = ''): string {
  if (value === null || value === undefined) return unit === 'PEN' ? 'Sin precio' : 'Sin dato';
  if (typeof value === 'number') return formatNumericCell(value, unit, column);
  if (typeof value === 'boolean') return value ? 'Sí' : 'No';
  if (Array.isArray(value)) return formatSeriesCell(value, unit);
  return String(value);
}
function tableUnit(column: string, data: VisualRead): string {
  if (column === 'cost' || column === 'price') return 'PEN';
  if (column === 'x') return data.x_unit || '';
  if (['value', 'series', 'low', 'q1', 'q3', 'high'].includes(column)) return data.unit;
  return '';
}
export function DashboardTable({
  data,
  timeline = false,
}: {
  data: VisualRead;
  timeline?: boolean;
}) {
  const columns = data.columns.length
    ? data.columns
    : [...new Set(data.rows.flatMap((r) => Object.keys(r)))].filter(
        (k) =>
          !['component', 'system', 'padron'].includes(k) || !data.rows.some((r) => 'label' in r),
      );
  if (!data.rows.length)
    return <p className="dashboard-empty-visual">Sin coincidencias para estos filtros.</p>;
  if (timeline)
    return (
      <ol className="dashboard-timeline">
        {data.rows.map((r, i) => (
          <li key={i}>
            <time>{formatCell(r.date)}</time>
            <strong>{formatCell(r.description || r.component || r.maintenance)}</strong>
            <small>
              {formatCell(r.padron)} · OT {formatCell(r.work_order)} · {formatCell(r.code)}
            </small>
          </li>
        ))}
      </ol>
    );
  return (
    <div className="dashboard-data-table">
      <table aria-label="Datos de la tarjeta">
        <thead>
          <tr>
            {columns.map((k) => (
              <th key={k} data-column={k}>
                {names[k] || k}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.rows.map((r, i) => (
            <tr key={i}>
              {columns.map((k) => (
                <td key={k} data-column={k}>
                  {formatCell(r[k], tableUnit(k, data), k)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function exportPage(data: VisualRead, title: string) {
  const columns = data.columns.length
    ? data.columns
    : [...new Set(data.rows.flatMap((r) => Object.keys(r)))];
  const cell = (v: unknown, column = '') =>
    '"' +
    formatCell(v, column ? tableUnit(column, data) : '', column)
      .replace(/^[=+@\-\t\r]/, "'$&")
      .replaceAll('"', '""') +
    '"';
  const blob = new Blob(
    [
      '\ufeff' +
        [
          columns.map((k) => cell(names[k] || k)).join(','),
          ...data.rows.map((r) => columns.map((k) => cell(r[k], k)).join(',')),
        ].join('\r\n'),
    ],
    { type: 'text/csv;charset=utf-8' },
  );
  const url = URL.createObjectURL(blob),
    a = document.createElement('a');
  a.href = url;
  a.download = title.replace(/[^\p{L}\p{N} -]/gu, '') + '.csv';
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const numeric = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const seriesNumber = (v: unknown) => (numeric(v) ? v : 0);
export function DashboardGraphic({
  data,
  visual,
  title,
}: {
  data: VisualRead;
  visual: string;
  title: string;
}) {
  const [active, setActive] = useState<VisualRow | null>(null);
  const figure = useRef<HTMLElement>(null);
  const [svgWidth, setSvgWidth] = useState(720);
  useEffect(() => {
    const element = figure.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) =>
      setSvgWidth(Math.max(220, Math.floor(entry.contentRect.width))),
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, [data.rows, visual]);
  const rows = data.rows;
  if (!rows.length)
    return <p className="dashboard-empty-visual">Sin coincidencias para estos filtros.</p>;
  const nums = rows
    .flatMap((r) => [
      r.value,
      ...(visual === 'box' ? [r.low, r.high] : []),
      ...(r.series || []).map((s) => s.value),
    ])
    .filter(numeric);
  const maximum = Math.max(data.unit === '%' ? 100 : 1, ...nums),
    minimum = Math.min(0, ...nums);
  if (visual === 'matrix') {
    const columns = [...new Set(rows.flatMap((r) => (r.series || []).map((s) => s.label)))].slice(
      0,
      30,
    );
    return (
      <div className="dashboard-heatmap">
        <table aria-label={title}>
          <thead>
            <tr>
              <th>Grupo</th>
              {columns.map((c) => (
                <th key={c}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                <th>{r.label}</th>
                {columns.map((c) => {
                  const value = r.series?.find((s) => s.label === c)?.value;
                  const color = numeric(value)
                    ? `rgba(188,76,35,${0.06 + (Math.abs(value) / maximum) * 0.5})`
                    : typeof value === 'string'
                      ? value.includes('Vencido')
                        ? '#fbe6e2'
                        : value.includes('Proximo')
                          ? '#fff0dc'
                          : '#eef3ed'
                      : 'transparent';
                  return (
                    <td
                      key={c}
                      style={{ background: color }}
                      title={`${r.label} · ${c}: ${formatCell(value, data.unit)}`}
                    >
                      {formatCell(value, data.unit)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }
  if (!nums.length)
    return (
      <p className="dashboard-empty-visual">
        {data.unit === 'PEN' ? 'Sin precios disponibles.' : 'Sin valores evaluables.'}
      </p>
    );
  if (visual === 'calendar')
    return (
      <div className="dashboard-calendar">
        {rows.map((r, i) => (
          <div key={i}>
            <time>{r.label}</time>
            <strong>{formatCell(r.value)}</strong>
            <small>eventos previstos</small>
          </div>
        ))}
      </div>
    );
  if (['bars', 'stacked', 'grouped', 'coverage', 'diverging', 'histogram', 'box'].includes(visual))
    return (
      <div className="dashboard-bars" role="group" aria-label={title}>
        {rows.map((r, i) => {
          const label =
            visual === 'histogram' &&
            isKilometerUnit(data.x_unit || '') &&
            numeric(r.low) &&
            numeric(r.high)
              ? `${kilometers(r.low)}–${kilometers(r.high)} km`
              : r.label;
          const series = r.series || [],
            total = series.reduce((n, s) => n + seriesNumber(s.value), 0);
          const extent = maximum - minimum,
            zero = (-minimum / extent) * 100;
          return (
            <div key={i} className="dashboard-bar-row">
              <div>
                <strong>{label}</strong>
                <b>
                  {formatCell(r.value, data.unit)}
                  {r.n !== undefined && <small> · n={r.n}</small>}
                </b>
              </div>
              {visual === 'box' ? (
                numeric(r.value) &&
                numeric(r.low) &&
                numeric(r.high) &&
                numeric(r.q1) &&
                numeric(r.q3) ? (
                  <div
                    className="dashboard-box-track"
                    tabIndex={0}
                    aria-label={`${r.label}: mínimo ${formatCell(r.low, data.unit)}, Q1 ${formatCell(r.q1, data.unit)}, mediana ${formatCell(r.value, data.unit)}, Q3 ${formatCell(r.q3, data.unit)}, máximo ${formatCell(r.high, data.unit)}`}
                  >
                    <i
                      style={{
                        left: (100 * (r.low - minimum)) / extent + '%',
                        width: (100 * (r.high - r.low)) / extent + '%',
                      }}
                    />
                    <span
                      style={{
                        left: (100 * (r.q1 - minimum)) / extent + '%',
                        width: (100 * (r.q3 - r.q1)) / extent + '%',
                      }}
                    />
                    <b style={{ left: (100 * (r.value - minimum)) / extent + '%' }} />
                  </div>
                ) : (
                  <small>Sin observaciones evaluables</small>
                )
              ) : series.length ? (
                <div className={visual === 'grouped' ? 'dashboard-grouped' : 'dashboard-stacked'}>
                  {series.map((s, j) => (
                    <div
                      key={j}
                      title={`${s.label}: ${formatCell(s.value, data.unit)}`}
                      style={{
                        width:
                          visual === 'grouped'
                            ? '100%'
                            : (100 * seriesNumber(s.value)) / Math.max(1, total) + '%',
                        background:
                          visual === 'grouped' ? 'transparent' : colors[j % colors.length],
                      }}
                    >
                      {visual === 'grouped' && (
                        <>
                          <small>
                            {s.label} · {formatCell(s.value, data.unit)}
                          </small>
                          <i
                            style={{
                              width: (100 * Math.abs(seriesNumber(s.value))) / maximum + '%',
                              background: colors[j % colors.length],
                            }}
                          />
                        </>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <div
                  className={'dashboard-simple-bar ' + (visual === 'diverging' ? 'diverging' : '')}
                >
                  {visual === 'diverging' && (
                    <span className="dashboard-zero" style={{ left: zero + '%' }} />
                  )}
                  <i
                    style={{
                      position: visual === 'diverging' ? 'absolute' : 'static',
                      left:
                        visual === 'diverging'
                          ? Math.min(zero, ((seriesNumber(r.value) - minimum) / extent) * 100) + '%'
                          : undefined,
                      width:
                        (visual === 'diverging'
                          ? (100 * Math.abs(seriesNumber(r.value))) / extent
                          : (100 * Math.abs(seriesNumber(r.value))) /
                            Math.max(maximum, Math.abs(minimum))) + '%',
                      background: seriesNumber(r.value) < 0 ? '#b42d1c' : colors[0],
                    }}
                  />
                </div>
              )}
              {series.length > 0 && visual !== 'grouped' && (
                <small>
                  {series.map((s) => `${s.label}: ${formatCell(s.value, data.unit)}`).join(' · ')}
                </small>
              )}
            </div>
          );
        })}
      </div>
    );
  const left = svgWidth < 420 ? 45 : 65,
    width = Math.max(130, svgWidth - left - (visual === 'pareto' ? 45 : 15)),
    bottom = 210,
    top = 15;
  const numericX = (r: VisualRow, i: number) =>
    visual === 'scatter'
      ? numeric(r.x)
        ? r.x
        : typeof r.x === 'string'
          ? Date.parse(r.x)
          : NaN
      : i;
  const xs = rows.map(numericX).filter(Number.isFinite),
    dateX = data.x_unit === 'fecha';
  const xmin = dateX ? Math.min(...xs) : Math.min(0, ...xs),
    xmax = Math.max(xmin + 1, ...xs);
  const xp = (r: VisualRow, i: number) =>
    left +
    (visual === 'scatter' ? (numericX(r, i) - xmin) / (xmax - xmin) : (i + 0.5) / rows.length) *
      width;
  let running = 0;
  const cumulative = rows.map((r) => {
    const before = running;
    running += seriesNumber(r.value);
    return { before, after: running };
  });
  const max =
    visual === 'waterfall'
      ? Math.max(1, ...cumulative.flatMap((r) => [r.before, r.after]))
      : maximum;
  const min =
    visual === 'waterfall'
      ? Math.min(0, ...cumulative.flatMap((r) => [r.before, r.after]))
      : minimum;
  const yp = (value: number) => bottom - ((value - min) / (max - min)) * (bottom - top);
  const paths = (get: (r: VisualRow) => unknown, percent = false) => {
    const result: string[] = [];
    let d = '';
    rows.forEach((r, i) => {
      const v = get(r);
      if (!numeric(v)) {
        if (d) result.push(d);
        d = '';
      } else
        d +=
          (d ? ' L' : 'M') +
          xp(r, i) +
          ',' +
          (percent ? bottom - (v / 100) * (bottom - top) : yp(v));
    });
    if (d) result.push(d);
    return result;
  };
  const seriesNames =
    visual === 'line'
      ? [...new Set(rows.flatMap((r) => (r.series || []).map((s) => s.label)))]
      : [];
  const curves = seriesNames.length
    ? seriesNames.map((name, j) => ({
        name,
        color: colors[j % colors.length],
        get: (r: VisualRow) => r.series?.find((s) => s.label === name)?.value,
      }))
    : [{ name: 'Valor', color: colors[0], get: (r: VisualRow) => r.value }];
  return (
    <figure className="dashboard-svg-figure" aria-label={title} ref={figure}>
      <figcaption role="status">
        {active
          ? `${active.label} · ${formatCell(active.value, data.unit)}${active.x !== undefined ? ' · X: ' + formatCell(active.x, data.x_unit) : ''}${active.cumulative !== undefined ? ' · Acumulado: ' + formatCell(active.cumulative) + ' %' : ''}${active.series ? ' · ' + active.series.map((s) => `${s.label}: ${formatCell(s.value, data.unit)}`).join(' · ') : ''}`
          : 'Pasa el cursor, toca o enfoca un punto para ver sus valores.'}
      </figcaption>
      <svg viewBox={`0 0 ${svgWidth} 245`} style={{ height: 245 }} role="group" aria-label={title}>
        <line x1={left} x2={left + width} y1={yp(0)} y2={yp(0)} stroke="#bdc8c2" />
        <text x="3" y={top + 9}>
          {svgWidth < 500
            ? new Intl.NumberFormat('es-PE', {
                notation: 'compact',
                maximumFractionDigits: isKilometerUnit(data.unit) ? 0 : 1,
              }).format(max)
            : formatCell(max, data.unit)}
        </text>
        <text x="3" y={bottom}>
          {formatCell(min, data.unit)}
        </text>
        <text x={left} y="241">
          {data.unit || 'Observaciones'}
          {visual === 'scatter' ? ' · eje X: ' + (data.x_unit || 'valor publicado') : ''}
        </text>
        {visual === 'line' &&
          curves.flatMap((c, j) =>
            paths(c.get).map((d, i) => (
              <path key={j + '-' + i} d={d} stroke={c.color} fill="none" strokeWidth="3" />
            )),
          )}
        {visual === 'pareto' && (
          <>
            <text x={left + width + 6} y={top + 9}>
              100 %
            </text>
            <text x={left + width + 6} y={bottom}>
              0 %
            </text>
            {paths((r) => r.cumulative, true).map((d, i) => (
              <path key={i} d={d} stroke={colors[1]} fill="none" strokeWidth="3" />
            ))}
          </>
        )}
        {rows.map((r, i) => {
          if (!numeric(r.value) || (visual === 'scatter' && !Number.isFinite(numericX(r, i))))
            return null;
          const x = xp(r, i),
            y = yp(r.value),
            barWidth = Math.max(2, Math.min(70, (width / rows.length) * 0.6));
          const from = visual === 'waterfall' ? cumulative[i].before : 0,
            to = visual === 'waterfall' ? cumulative[i].after : r.value;
          return (
            <g
              key={i}
              tabIndex={0}
              role="button"
              aria-label={`${r.label}: ${formatCell(r.value, data.unit)}`}
              onFocus={() => setActive(r)}
              onPointerEnter={() => setActive(r)}
              onClick={() => setActive(r)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  setActive(r);
                }
              }}
            >
              <title>
                {r.label} · {formatCell(r.value, data.unit)}
              </title>
              {['columns', 'pareto', 'waterfall'].includes(visual) ? (
                <rect
                  x={x - barWidth / 2}
                  y={Math.min(yp(from), yp(to))}
                  width={barWidth}
                  height={Math.max(1, Math.abs(yp(from) - yp(to)))}
                  fill={r.value < 0 ? '#b42d1c' : colors[0]}
                />
              ) : visual === 'line' && seriesNames.length ? (
                curves.map((c, j) => {
                  const v = c.get(r);
                  return numeric(v) ? (
                    <circle key={j} cx={x} cy={yp(v)} r="5" fill={c.color} />
                  ) : null;
                })
              ) : (
                <circle cx={x} cy={y} r="6" fill={colors[0]} />
              )}
              {visual === 'pareto' && numeric(r.cumulative) && (
                <circle
                  cx={x}
                  cy={bottom - (r.cumulative / 100) * (bottom - top)}
                  r="5"
                  fill={colors[1]}
                />
              )}
              {visual !== 'scatter' &&
                (i % Math.ceil(rows.length / Math.max(2, Math.floor(width / 85))) === 0 ||
                  i === rows.length - 1) && (
                  <text x={x} y="225" textAnchor="middle">
                    {String(r.label).slice(0, svgWidth < 420 ? 8 : 12)}
                  </text>
                )}
            </g>
          );
        })}
      </svg>
      {!!seriesNames.length && (
        <div className="dashboard-chart-legend">
          {curves.map((c) => (
            <span key={c.name}>
              <i style={{ background: c.color }} />
              {c.name}
            </span>
          ))}
        </div>
      )}
      {visual === 'pareto' && (
        <small>
          Naranja: valor · verde: acumulado 0–100 % sobre todos los grupos, incluido Otros.
        </small>
      )}
    </figure>
  );
}
