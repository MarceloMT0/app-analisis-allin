import type { LiquidDetailState } from './LiquidConsumption';
import { liquidMonthChoices } from './liquidEvidence';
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

export function updateLiquidQuery(patch: ViewQueryPatch, reset = true, push = false) {
  navigateViewQuery(patch, reset ? rankingKeys : [], !push);
}

export function readLiquidDetail(params: URLSearchParams): LiquidDetailState {
  const months = Number(params.get(detailFields.months));
  return {
    months: liquidMonthChoices.some((choice) => choice === months) ? months : 6,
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
