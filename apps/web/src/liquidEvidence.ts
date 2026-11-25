import type { LiquidHistory, LiquidOptions, LiquidRow } from './liquidConsumptionApi';

export const liquidMonthChoices = [3, 6, 12] as const;
export const liquidEvidencePageSize = 25;
export type LiquidMonth = LiquidHistory['items'][number];

export function readLiquidDate(
  until: string,
  metadata?: Pick<LiquidOptions, 'coverage_start' | 'coverage_end'>,
) {
  const earliest = metadata?.coverage_start;
  const latest = metadata?.coverage_end;
  const end = until || latest || '';
  const validDate = Boolean(end && (!earliest || end >= earliest) && (!latest || end <= latest));
  return { end, validDate };
}

export function liquidMonthWindow(month: LiquidMonth) {
  const { date_from, date_to, consumption, no_distance_in_month } = month;
  if (no_distance_in_month) return { from: date_from, to: date_to };
  return {
    from: consumption.window_start || date_from,
    to: consumption.window_end || date_to,
  };
}

export function liquidDetailRow(
  ranked: LiquidRow | undefined,
  history: LiquidHistory | undefined,
  until: string,
) {
  if (ranked) return ranked;
  const latest = history?.items.at(-1);
  if (!latest || latest.date_to !== until) return undefined;
  return latest.consumption;
}

export function liquidHistoryRequest(
  base: Record<string, string>,
  months: number,
  sites: string[],
) {
  const query = new URLSearchParams({ ...base, months: String(months) });
  for (const site of sites) query.append('site', site);
  return query.toString();
}

export function liquidEvidenceRequest(
  calculation: string,
  liquid: string,
  unit: string,
  from: string,
  to: string,
  offset: number,
) {
  return new URLSearchParams({
    calculation_id: calculation,
    liquid_id: liquid,
    unit,
    date_from: from,
    date_to: to,
    offset: String(offset),
    limit: String(liquidEvidencePageSize),
  }).toString();
}
