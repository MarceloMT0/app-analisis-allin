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
const barVisuals = new Set([
  'bars',
  'stacked',
  'grouped',
  'coverage',
  'diverging',
  'histogram',
  'box',
]);
const cartesianColumns = new Set(['columns', 'pareto', 'waterfall']);
const negativeColor = '#b42d1c';
const plotTop = 15;
const plotBottom = 210;

type GraphicRange = { maximum: number; minimum: number };
type GraphicProps = { data: VisualRead; visual: string; title: string };

function graphicRange(rows: VisualRow[], box: boolean, unit: string) {
  const values = rows
    .flatMap((row) => [
      row.value,
      ...(box ? [row.low, row.high] : []),
      ...(row.series || []).map((series) => series.value),
    ])
    .filter(numeric);
  return {
    available: values.length > 0,
    maximum: Math.max(unit === '%' ? 100 : 1, ...values),
    minimum: Math.min(0, ...values),
  };
}

function graphicSeriesNames(rows: VisualRow[]) {
  return [...new Set(rows.flatMap((row) => (row.series || []).map((series) => series.label)))];
}

function matrixColor(value: unknown, maximum: number) {
  if (numeric(value)) return `rgba(188,76,35,${0.06 + (Math.abs(value) / maximum) * 0.5})`;
  if (typeof value !== 'string') return 'transparent';
  if (value.includes('Vencido')) return '#fbe6e2';
  if (value.includes('Proximo')) return '#fff0dc';
  return '#eef3ed';
}

function MatrixRow({
  row,
  columns,
  unit,
  maximum,
}: {
  row: VisualRow;
  columns: string[];
  unit: string;
  maximum: number;
}) {
  const values = new Map<string, unknown>();
  for (const cell of row.series || []) {
    if (!values.has(cell.label)) values.set(cell.label, cell.value);
  }
  return (
    <tr>
      <th>{row.label}</th>
      {columns.map((column) => {
        const value = values.get(column);
        const formatted = formatCell(value, unit);
        return (
          <td
            key={column}
            style={{ background: matrixColor(value, maximum) }}
            title={`${row.label} · ${column}: ${formatted}`}
          >
            {formatted}
          </td>
        );
      })}
    </tr>
  );
}

function DashboardMatrix({
  data,
  title,
  maximum,
}: Omit<GraphicProps, 'visual'> & { maximum: number }) {
  const columns = graphicSeriesNames(data.rows).slice(0, 30);
  return (
    <div className="dashboard-heatmap">
      <table aria-label={title}>
        <thead>
          <tr>
            <th>Grupo</th>
            {columns.map((column) => (
              <th key={column}>{column}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.rows.map((row, index) => (
            <MatrixRow key={index} row={row} columns={columns} unit={data.unit} maximum={maximum} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DashboardCalendar({ rows }: { rows: VisualRow[] }) {
  return (
    <div className="dashboard-calendar">
      {rows.map((row, index) => (
        <div key={index}>
          <time>{row.label}</time>
          <strong>{formatCell(row.value)}</strong>
          <small>eventos previstos</small>
        </div>
      ))}
    </div>
  );
}

function barRowLabel(row: VisualRow, visual: string, xUnit?: string) {
  if (
    visual === 'histogram' &&
    isKilometerUnit(xUnit || '') &&
    numeric(row.low) &&
    numeric(row.high)
  )
    return `${kilometers(row.low)}–${kilometers(row.high)} km`;
  return row.label;
}

type BarScale = GraphicRange & { extent: number; zero: number };
type NumericBar = { row: VisualRow; unit: string; scale: BarScale };

function BoxTrack({ row, unit, scale }: NumericBar) {
  const { low, high, q1, q3, value } = row;
  if (!numeric(value) || !numeric(low) || !numeric(high) || !numeric(q1) || !numeric(q3)) {
    return <small>Sin observaciones evaluables</small>;
  }
  const position = (value: number) => (100 * (value - scale.minimum)) / scale.extent + '%';
  const width = (lower: number, upper: number) => (100 * (upper - lower)) / scale.extent + '%';
  return (
    <div
      className="dashboard-box-track"
      tabIndex={0}
      aria-label={`${row.label}: mínimo ${formatCell(low, unit)}, Q1 ${formatCell(q1, unit)}, mediana ${formatCell(value, unit)}, Q3 ${formatCell(q3, unit)}, máximo ${formatCell(high, unit)}`}
    >
      <i style={{ left: position(low), width: width(low, high) }} />
      <span style={{ left: position(q1), width: width(q1, q3) }} />
      <b style={{ left: position(value) }} />
    </div>
  );
}

type GraphicSeries = NonNullable<VisualRow['series']>;

function GroupedBars({
  series,
  unit,
  maximum,
}: {
  series: GraphicSeries;
  unit: string;
  maximum: number;
}) {
  return (
    <div className="dashboard-grouped">
      {series.map(({ label, value }, index) => {
        const formatted = formatCell(value, unit);
        return (
          <div
            key={index}
            title={`${label}: ${formatted}`}
            style={{ width: '100%', background: 'transparent' }}
          >
            <small>
              {label} · {formatted}
            </small>
            <i
              style={{
                width: (100 * Math.abs(seriesNumber(value))) / maximum + '%',
                background: colors[index % colors.length],
              }}
            />
          </div>
        );
      })}
    </div>
  );
}

function StackedBars({ series, unit }: { series: GraphicSeries; unit: string }) {
  const total = Math.max(
    1,
    series.reduce((sum, cell) => sum + seriesNumber(cell.value), 0),
  );
  return (
    <div className="dashboard-stacked">
      {series.map(({ label, value }, index) => (
        <div
          key={index}
          title={`${label}: ${formatCell(value, unit)}`}
          style={{
            width: (100 * seriesNumber(value)) / total + '%',
            background: colors[index % colors.length],
          }}
        />
      ))}
    </div>
  );
}

function ScalarBar({
  value,
  scale,
  diverging,
}: {
  value: number;
  scale: BarScale;
  diverging: boolean;
}) {
  const { extent, minimum, maximum, zero } = scale;
  return (
    <div className={'dashboard-simple-bar ' + (diverging ? 'diverging' : '')}>
      {diverging && <span className="dashboard-zero" style={{ left: zero + '%' }} />}
      <i
        style={{
          position: diverging ? 'absolute' : 'static',
          left: diverging ? Math.min(zero, ((value - minimum) / extent) * 100) + '%' : undefined,
          width:
            (diverging
              ? (100 * Math.abs(value)) / extent
              : (100 * Math.abs(value)) / Math.max(maximum, Math.abs(minimum))) + '%',
          background: value < 0 ? negativeColor : colors[0],
        }}
      />
    </div>
  );
}

function BarTrack({
  row,
  unit,
  scale,
  series,
  visual,
}: NumericBar & { series: GraphicSeries; visual: string }) {
  if (visual === 'box') return <BoxTrack row={row} unit={unit} scale={scale} />;
  if (!series.length)
    return (
      <ScalarBar value={seriesNumber(row.value)} scale={scale} diverging={visual === 'diverging'} />
    );
  if (visual === 'grouped')
    return <GroupedBars series={series} unit={unit} maximum={scale.maximum} />;
  return <StackedBars series={series} unit={unit} />;
}

function barSeriesLabel(series: GraphicSeries, unit: string) {
  return series.map(({ label, value }) => `${label}: ${formatCell(value, unit)}`).join(' · ');
}

function DashboardBarRow({
  row,
  unit,
  xUnit,
  visual,
  scale,
}: NumericBar & { xUnit?: string; visual: string }) {
  const series = row.series || [];
  return (
    <div className="dashboard-bar-row">
      <div>
        <strong>{barRowLabel(row, visual, xUnit)}</strong>
        <b>
          {formatCell(row.value, unit)}
          {row.n !== undefined && <small> · n={row.n}</small>}
        </b>
      </div>
      <BarTrack row={row} unit={unit} scale={scale} series={series} visual={visual} />
      {series.length > 0 && visual !== 'grouped' && <small>{barSeriesLabel(series, unit)}</small>}
    </div>
  );
}

function DashboardBars({ data, visual, title, range }: GraphicProps & { range: GraphicRange }) {
  const { minimum, maximum } = range;
  const extent = maximum - minimum;
  const scale = { minimum, maximum, extent, zero: (-minimum / extent) * 100 };
  return (
    <div className="dashboard-bars" role="group" aria-label={title}>
      {data.rows.map((row, index) => (
        <DashboardBarRow
          key={index}
          row={row}
          unit={data.unit}
          xUnit={data.x_unit}
          visual={visual}
          scale={scale}
        />
      ))}
    </div>
  );
}

function scatterX(row: VisualRow) {
  if (numeric(row.x)) return row.x;
  return typeof row.x === 'string' ? Date.parse(row.x) : NaN;
}

function horizontalPositions(
  rows: VisualRow[],
  scatter: boolean,
  unit: string | undefined,
  left: number,
  width: number,
) {
  if (!scatter) return rows.map((_, index) => left + ((index + 0.5) / rows.length) * width);
  const values = rows.map(scatterX);
  const available = values.filter(Number.isFinite);
  const min = unit === 'fecha' ? Math.min(...available) : Math.min(0, ...available);
  const max = Math.max(min + 1, ...available);
  return values.map((value) => left + ((value - min) / (max - min)) * width);
}

function waterfallRange(rows: VisualRow[], range: GraphicRange, active: boolean) {
  if (!active) return { ...range, cumulative: [] };
  let running = 0;
  const cumulative = rows.map((row) => {
    const before = running;
    running += seriesNumber(row.value);
    return { before, after: running };
  });
  const values = cumulative.flatMap(({ before, after }) => [before, after]);
  return { minimum: Math.min(0, ...values), maximum: Math.max(1, ...values), cumulative };
}

function cartesianLayout(data: VisualRead, visual: string, canvas: number, range: GraphicRange) {
  const left = canvas < 420 ? 45 : 65;
  const width = Math.max(130, canvas - left - (visual === 'pareto' ? 45 : 15));
  const x = horizontalPositions(data.rows, visual === 'scatter', data.x_unit, left, width);
  const { maximum, minimum, cumulative } = waterfallRange(data.rows, range, visual === 'waterfall');
  const y = (value: number) =>
    plotBottom - ((value - minimum) / (maximum - minimum)) * (plotBottom - plotTop);
  const barWidth = Math.max(2, Math.min(70, (width / data.rows.length) * 0.6));
  return { canvas, left, width, x, y, maximum, minimum, cumulative, barWidth };
}

type CartesianLayout = ReturnType<typeof cartesianLayout>;
const percentY = (value: number) => plotBottom - (value / 100) * (plotBottom - plotTop);

function graphicPaths(
  rows: VisualRow[],
  x: number[],
  y: (value: number) => number,
  get: (row: VisualRow) => unknown,
) {
  const result: string[] = [];
  let path = '';
  rows.forEach((row, index) => {
    const value = get(row);
    if (!numeric(value)) {
      if (path) result.push(path);
      path = '';
      return;
    }
    path += `${path ? ' L' : 'M'}${x[index]},${y(value)}`;
  });
  if (path) result.push(path);
  return result;
}

type GraphicCurve = { name: string; color: string; get: (row: VisualRow) => unknown };

function chartCurves(rows: VisualRow[], legend: string[]): GraphicCurve[] {
  if (!legend.length) return [{ name: 'Valor', color: colors[0], get: (row) => row.value }];
  const byRow = new Map(
    rows.map((row) => {
      const series = new Map<string, unknown>();
      for (const item of row.series || []) {
        if (!series.has(item.label)) series.set(item.label, item.value);
      }
      return [row, series];
    }),
  );
  return legend.map((name, index) => ({
    name,
    color: colors[index % colors.length],
    get: (row) => byRow.get(row)?.get(name),
  }));
}

const figureBaseTitle = 'Pasa el cursor, toca o enfoca un punto para ver sus valores.';

function activeGraphicDescription(active: VisualRow | null, data: VisualRead) {
  if (!active) return figureBaseTitle;
  const phrases = [`${active.label}`, formatCell(active.value, data.unit)];
  if (active.x !== undefined) phrases.push(`X: ${formatCell(active.x, data.x_unit)}`);
  if (active.cumulative !== undefined)
    phrases.push(`Acumulado: ${formatCell(active.cumulative)} %`);
  return (
    phrases.join(' · ') + (active.series ? ' · ' + barSeriesLabel(active.series, data.unit) : '')
  );
}

const compactAxisNumber = new Intl.NumberFormat('es-PE', {
  notation: 'compact',
  maximumFractionDigits: 1,
});
const compactAxisKilometers = new Intl.NumberFormat('es-PE', {
  notation: 'compact',
  maximumFractionDigits: 0,
});

function upperAxisLabel(canvas: number, maximum: number, unit: string) {
  if (canvas >= 500) return formatCell(maximum, unit);
  return (isKilometerUnit(unit) ? compactAxisKilometers : compactAxisNumber).format(maximum);
}

function GraphicAxes({
  data,
  visual,
  layout,
}: Pick<GraphicProps, 'data' | 'visual'> & { layout: CartesianLayout }) {
  const { canvas, left, width, y, minimum, maximum } = layout;
  return (
    <>
      <line x1={left} x2={left + width} y1={y(0)} y2={y(0)} stroke="#bdc8c2" />
      <text x="3" y={plotTop + 9}>
        {upperAxisLabel(canvas, maximum, data.unit)}
      </text>
      <text x="3" y={plotBottom}>
        {formatCell(minimum, data.unit)}
      </text>
      <text x={left} y="241">
        {data.unit || 'Observaciones'}
        {visual === 'scatter' ? ' · eje X: ' + (data.x_unit || 'valor publicado') : ''}
      </text>
    </>
  );
}

function ChartLineLayers({
  rows,
  curves,
  layout,
  visual,
}: {
  rows: VisualRow[];
  curves: GraphicCurve[];
  layout: CartesianLayout;
  visual: string;
}) {
  const { x, y, left, width } = layout;
  if (visual === 'line') {
    return curves.flatMap((curve, curveIndex) =>
      graphicPaths(rows, x, y, curve.get).map((path, index) => (
        <path
          key={`${curveIndex}-${index}`}
          d={path}
          stroke={curve.color}
          fill="none"
          strokeWidth="3"
        />
      )),
    );
  }
  if (visual !== 'pareto') return null;
  return (
    <>
      <text x={left + width + 6} y={plotTop + 9}>
        100 %
      </text>
      <text x={left + width + 6} y={plotBottom}>
        0 %
      </text>
      {graphicPaths(rows, x, percentY, (row) => row.cumulative).map((path, index) => (
        <path key={index} d={path} stroke={colors[1]} fill="none" strokeWidth="3" />
      ))}
    </>
  );
}

function ChartColumn({
  value,
  x,
  index,
  layout,
}: {
  value: number;
  x: number;
  index: number;
  layout: CartesianLayout;
}) {
  const { y, cumulative, barWidth } = layout;
  const span = cumulative[index];
  const from = y(span?.before ?? 0);
  const to = y(span?.after ?? value);
  return (
    <rect
      x={x - barWidth / 2}
      y={Math.min(from, to)}
      width={barWidth}
      height={Math.max(1, Math.abs(from - to))}
      fill={value < 0 ? negativeColor : colors[0]}
    />
  );
}

function ChartPointMark({
  row,
  value,
  x,
  index,
  layout,
  visual,
  curves,
  hasSeries,
}: {
  row: VisualRow;
  value: number;
  x: number;
  index: number;
  layout: CartesianLayout;
  visual: string;
  curves: GraphicCurve[];
  hasSeries: boolean;
}) {
  const { y } = layout;
  if (cartesianColumns.has(visual))
    return <ChartColumn value={value} x={x} index={index} layout={layout} />;
  if (hasSeries && visual === 'line') {
    return curves.map((curve, index) => {
      const seriesValue = curve.get(row);
      return numeric(seriesValue) ? (
        <circle key={index} cx={x} cy={y(seriesValue)} r="5" fill={curve.color} />
      ) : null;
    });
  }
  return <circle cx={x} cy={y(value)} r="6" fill={colors[0]} />;
}

function ChartPointLabel({
  label,
  index,
  count,
  layout,
  visual,
}: {
  label: string | undefined;
  index: number;
  count: number;
  layout: CartesianLayout;
  visual: string;
}) {
  const { canvas, width, x } = layout;
  if (visual === 'scatter') return null;
  const stride = Math.ceil(count / Math.max(2, Math.floor(width / 85)));
  if (index % stride !== 0 && index !== count - 1) return null;
  return (
    <text x={x[index]} y="225" textAnchor="middle">
      {String(label).slice(0, canvas < 420 ? 8 : 12)}
    </text>
  );
}

function ChartPoint({
  row,
  index,
  count,
  unit,
  visual,
  layout,
  curves,
  hasSeries,
  activate,
}: {
  row: VisualRow;
  index: number;
  count: number;
  unit: string;
  visual: string;
  layout: CartesianLayout;
  curves: GraphicCurve[];
  hasSeries: boolean;
  activate: (row: VisualRow) => void;
}) {
  const x = layout.x[index];
  if (!numeric(row.value) || (visual === 'scatter' && !Number.isFinite(x))) return null;
  const activateRow = () => activate(row);
  const label = formatCell(row.value, unit);
  return (
    <g
      tabIndex={0}
      role="button"
      aria-label={`${row.label}: ${label}`}
      onFocus={activateRow}
      onPointerEnter={activateRow}
      onClick={activateRow}
      onKeyDown={(event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          activateRow();
        }
      }}
    >
      <title>
        {row.label} · {label}
      </title>
      <ChartPointMark
        row={row}
        value={row.value}
        x={x}
        index={index}
        layout={layout}
        visual={visual}
        curves={curves}
        hasSeries={hasSeries}
      />
      {visual === 'pareto' && numeric(row.cumulative) && (
        <circle cx={x} cy={percentY(row.cumulative)} r="5" fill={colors[1]} />
      )}
      <ChartPointLabel
        label={row.label}
        index={index}
        count={count}
        layout={layout}
        visual={visual}
      />
    </g>
  );
}

function useGraphicInteraction(rows: VisualRow[], visual: string) {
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
  }, [rows, visual]);
  return { active, setActive, figure, svgWidth };
}

type GraphicInteraction = ReturnType<typeof useGraphicInteraction>;

function ChartLegend({ curves }: { curves: GraphicCurve[] }) {
  return (
    <div className="dashboard-chart-legend">
      {curves.map((curve) => (
        <span key={curve.name}>
          <i style={{ background: curve.color }} />
          {curve.name}
        </span>
      ))}
    </div>
  );
}

function DashboardCartesian({
  data,
  visual,
  title,
  range,
  interaction,
}: GraphicProps & { range: GraphicRange; interaction: GraphicInteraction }) {
  const { active, setActive, figure, svgWidth } = interaction;
  const layout = cartesianLayout(data, visual, svgWidth, range);
  const legend = visual === 'line' ? graphicSeriesNames(data.rows) : [];
  const curves = chartCurves(data.rows, legend);
  const hasSeries = legend.length > 0;
  return (
    <figure className="dashboard-svg-figure" aria-label={title} ref={figure}>
      <figcaption role="status">{activeGraphicDescription(active, data)}</figcaption>
      <svg viewBox={`0 0 ${svgWidth} 245`} style={{ height: 245 }} role="group" aria-label={title}>
        <GraphicAxes data={data} visual={visual} layout={layout} />
        <ChartLineLayers rows={data.rows} curves={curves} visual={visual} layout={layout} />
        {data.rows.map((row, index) => (
          <ChartPoint
            key={index}
            row={row}
            index={index}
            count={data.rows.length}
            unit={data.unit}
            visual={visual}
            layout={layout}
            curves={curves}
            hasSeries={hasSeries}
            activate={setActive}
          />
        ))}
      </svg>
      {hasSeries && <ChartLegend curves={curves} />}
      {visual === 'pareto' && (
        <small>
          Naranja: valor · verde: acumulado 0–100 % sobre todos los grupos, incluido Otros.
        </small>
      )}
    </figure>
  );
}

export function DashboardGraphic({ data, visual, title }: GraphicProps) {
  const interaction = useGraphicInteraction(data.rows, visual);
  const rows = data.rows;
  if (!rows.length)
    return <p className="dashboard-empty-visual">Sin coincidencias para estos filtros.</p>;
  const range = graphicRange(rows, visual === 'box', data.unit);
  if (visual === 'matrix')
    return <DashboardMatrix data={data} title={title} maximum={range.maximum} />;
  if (!range.available) {
    return (
      <p className="dashboard-empty-visual">
        {data.unit === 'PEN' ? 'Sin precios disponibles.' : 'Sin valores evaluables.'}
      </p>
    );
  }
  if (visual === 'calendar') return <DashboardCalendar rows={rows} />;
  if (barVisuals.has(visual))
    return <DashboardBars data={data} visual={visual} title={title} range={range} />;
  return (
    <DashboardCartesian
      data={data}
      visual={visual}
      title={title}
      range={range}
      interaction={interaction}
    />
  );
}
