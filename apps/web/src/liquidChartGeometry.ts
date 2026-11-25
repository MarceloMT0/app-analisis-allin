export const liquidChartSeries = [
  { name: 'Padrón', color: 'var(--accent, #bd481f)' },
  { name: 'Familia', color: '#31826a' },
  { name: 'Flota', color: '#637ea5' },
];

const number = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 2 });
export const formatLiquidChartNumber = (value: number) => number.format(value);

export interface LiquidChartPoint {
  key: string;
  label: string;
  title: string;
  values: [number | null, number | null, number | null];
  detail?: string;
  caption?: string;
  window?: string;
  issues?: string[];
  noDistance?: boolean;
}

export function liquidChartScale(points: readonly LiquidChartPoint[]) {
  const values = points.flatMap((point) =>
    point.values.filter((value): value is number => value !== null),
  );
  const max = Math.max(1, ...values);
  const min = Math.min(0, ...values);
  const x = (index: number) =>
    points.length === 1 ? 355 : 55 + (index * 600) / (points.length - 1);
  const y = (value: number) => 190 - ((value - min) / (max - min)) * 160;
  return { max, min, x, y };
}

export function liquidChartBand(index: number, count: number, x: (index: number) => number) {
  const center = x(index);
  const left = index === 0 ? 0 : (x(index - 1) + center) / 2;
  const right = index === count - 1 ? 710 : (center + x(index + 1)) / 2;
  return {
    left: (left / 710) * 100,
    width: ((right - left) / 710) * 100,
    label: ((center - left) / (right - left)) * 100,
  };
}

export function isLiquidPointWithoutDistance(point: LiquidChartPoint | undefined, series: number) {
  return series === 0 && point?.noDistance === true;
}

export function liquidPreviousValue(
  points: readonly LiquidChartPoint[],
  index: number,
  series: number,
) {
  const previous = points[index - 1];
  if (
    isLiquidPointWithoutDistance(points[index], series) ||
    isLiquidPointWithoutDistance(previous, series)
  )
    return null;
  return previous?.values[series] ?? null;
}

export function liquidChartKey(key: string, index: number, count: number) {
  switch (key) {
    case 'ArrowRight':
      return Math.min(count - 1, index + 1);
    case 'ArrowLeft':
      return Math.max(0, index - 1);
    case 'Home':
      return 0;
    case 'End':
      return count - 1;
    default:
      return null;
  }
}
