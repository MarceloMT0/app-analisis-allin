import { kilometers } from './distanceFormat';
import type { HistoricalCondition, HistoricalSummary } from './historicalLifeApi';

export const historyConditionLabels: Record<HistoricalCondition, string> = {
  GLOBAL: 'Todas',
  NUEVO: 'Nuevo',
  REPARADO: 'Reparado',
  GENERAL: 'Mixto',
  'NO RESUELTA': 'No resuelta',
};

export function historyKilometers(value: number | null) {
  return value == null ? '—' : `${kilometers(value)} km`;
}

export function historicalFrequency(item: HistoricalSummary) {
  const { frequency_min_km: min, frequency_max_km: max } = item;
  if (min == null || max == null) return 'Sin frecuencia definida';
  return min === max ? historyKilometers(min) : `${kilometers(min)}–${kilometers(max)} km`;
}

export function historicalMedian(value: number | null) {
  return value == null ? 'Historial insuficiente' : historyKilometers(value);
}
