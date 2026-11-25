import type { LiquidDetailState } from './LiquidConsumption';
import type { LiquidOptions } from './liquidConsumptionApi';
import { navigateViewQuery } from './navigation';
import type { ViewQueryPatch } from './queryFilters';

const detailFields = {
  months: 'liquidMonths',
  outputs: 'liquidOutputs',
  offset: 'liquidOutputOffset',
  from: 'liquidOutputFrom',
  to: 'liquidOutputTo',
};
const detailKeys = ['vehicle', ...Object.values(detailFields)];
const rankingKeys = ['offset', ...detailKeys];
export const clearLiquidDetail = Object.fromEntries(detailKeys.map((key) => [key, null]));

export function liquidOffset(raw: string | null) {
  return Number.isFinite(Number(raw)) ? Math.max(0, Math.floor(Number(raw))) : 0;
}

export function readLiquidDate(until: string, metadata?: LiquidOptions) {
  const end = until || metadata?.coverage_end || '';
  const validDate = Boolean(
    end &&
    (!metadata?.coverage_start || end >= metadata.coverage_start) &&
    (!metadata?.coverage_end || end <= metadata.coverage_end),
  );
  return { end, validDate };
}

export function updateLiquidQuery(patch: ViewQueryPatch, reset = true, push = false) {
  navigateViewQuery(patch, reset ? rankingKeys : [], !push);
}

export function readLiquidDetail(params: URLSearchParams): LiquidDetailState {
  const months = Number(params.get(detailFields.months));
  return {
    months: [3, 6, 12].includes(months) ? months : 6,
    outputs: params.get(detailFields.outputs) === '1',
    offset: liquidOffset(params.get(detailFields.offset)),
    from: params.get(detailFields.from) || '',
    to: params.get(detailFields.to) || '',
  };
}

export function writeLiquidDetail(patch: Partial<LiquidDetailState>) {
  updateLiquidQuery(
    Object.fromEntries(
      Object.entries(patch).map(([key, value]) => [
        detailFields[key as keyof LiquidDetailState],
        value === true ? '1' : value ? String(value) : null,
      ]),
    ),
    false,
  );
}
