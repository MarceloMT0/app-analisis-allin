import type { LiquidOptions } from './liquidConsumptionApi';
import { readLiquidDate } from './liquidEvidence';

export function defaultFleetLiquid(liquids: LiquidOptions['liquids'] = []) {
  return liquids.find((item) => item.component === 'ACEITE MOTOR') || liquids[0];
}

export function liquidPublicationFilters(next: LiquidOptions, current: URLSearchParams) {
  const requested = current.get('liquid');
  const until = current.get('until');
  const liquid =
    next.liquids.find((item) => item.id === requested) || defaultFleetLiquid(next.liquids);
  return {
    liquidCalculation: next.calculation_id,
    liquid: liquid?.id || null,
    until: until && readLiquidDate(until, next).validDate ? until : null,
    recentOffset: null,
  };
}
