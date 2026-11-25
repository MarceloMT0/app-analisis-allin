import type { SevereAlert } from './alertsApi';
import { number } from './api';
import { kilometers } from './distanceFormat';

type Metrics = SevereAlert['metrics'];
type Case = Pick<SevereAlert, 'kind' | 'metrics'>;
type DetailMetric = { label: string; observed: string; reference?: string };

function metric(value: unknown, distance = false) {
  const parsed = typeof value === 'string' && value.trim() ? Number(value) : value;
  if (typeof parsed !== 'number' || !Number.isFinite(parsed)) return '—';
  return distance ? kilometers(parsed) : number(parsed);
}

function quantity(m: Metrics) {
  return `${metric(m.quantity)} ${m.unit || ''}`;
}

function incompatibilityReason(m: Metrics) {
  return String(m.reason || 'No cumple la compatibilidad declarada');
}

export function alertRowMetric({ kind, metrics: m }: Case) {
  switch (kind) {
    case 'overdue':
      return `${metric(m.excess_km, true)} km de exceso`;
    case 'liquid':
      return `${metric(m.ratio)}× el promedio comparable`;
    case 'repeated':
      return m.case_type === 'QUOTA_EXCEEDED'
        ? `${quantity(m)} · cupo ${metric(m.quota)}`
        : `${metric(m.km_between, true)} km entre salidas`;
    case 'incompatibility':
      return incompatibilityReason(m);
  }
}

function repeatedDetailMetric(m: Metrics): DetailMetric {
  if (m.case_type === 'QUOTA_EXCEEDED') {
    return {
      label: 'Cantidad observada',
      observed: quantity(m),
      reference: `Cupo: ${metric(m.quota)} ${m.unit || ''}`,
    };
  }
  return {
    label: 'Recorrido entre salidas',
    observed: `${metric(m.km_between, true)} km`,
    reference: `Referencia: ${metric(m.frequency_km, true)} km · ${metric(m.life_percent)}% de vida`,
  };
}

export function alertDetailMetric({ kind, metrics: m }: Case): DetailMetric {
  switch (kind) {
    case 'overdue':
      return {
        label: 'Exceso de recorrido',
        observed: `${metric(m.excess_km, true)} km`,
        reference: `${metric(m.distance_km, true)} / ${metric(m.frequency_km, true)} km · ${metric(m.percent)}% de referencia`,
      };
    case 'liquid':
      return {
        label: 'Consumo observado',
        observed: `${metric(m.quantity_gallons)} GLN`,
        reference: `${alertRowMetric({ kind, metrics: m })} · +${metric(m.difference_percent)}%`,
      };
    case 'repeated':
      return repeatedDetailMetric(m);
    case 'incompatibility':
      return { label: 'Motivo del caso', observed: incompatibilityReason(m) };
  }
}
