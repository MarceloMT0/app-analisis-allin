import { BusFront, Gauge, History, Sparkles, Wrench } from 'lucide-react';
import { number } from './api';
import {
  historicalFrequency,
  historicalMedian,
  historyConditionLabels,
} from './fleetHistoricalLabels';
import { updateHistoryQuery } from './fleetHistoricalQuery';
import type {
  HistoricalCondition,
  HistoricalLifePanel,
  HistoricalSummary,
} from './historicalLifeApi';

export function HistoricalHeadline({ data }: { data: HistoricalLifePanel }) {
  const { summary } = data;
  return (
    <div className="history-summary">
      <div>
        <span className="history-icon-label">
          <History size={18} aria-hidden="true" />
          {summary.metric_kind === 'output_interval'
            ? 'Intervalo entre salidas · mediana'
            : 'Duración observada · mediana'}
        </span>
        <strong>{historicalMedian(summary.median_km)}</strong>
        <small>
          {number(summary.valid_intervals)} intervalos válidos · mínimo {data.minimum_intervals}
        </small>
      </div>
      <div>
        <span className="history-icon-label">
          <Gauge size={18} aria-hidden="true" />
          Frecuencia vigente
        </span>
        <strong>{historicalFrequency(summary)}</strong>
        {summary.missing_references > 0 && (
          <small>{number(summary.missing_references)} referencias sin frecuencia</small>
        )}
      </div>
      <div>
        <span className="history-icon-label">
          <BusFront size={18} aria-hidden="true" />
          Buses con evidencia
        </span>
        <strong>{number(summary.affected_vehicles)}</strong>
        <small>{number(summary.excluded_intervals)} intervalos excluidos</small>
      </div>
    </div>
  );
}

export function HistoricalConditionComparison({
  items,
  condition,
  disabled,
}: {
  items: HistoricalSummary[];
  condition: HistoricalCondition;
  disabled: boolean;
}) {
  const comparisons = items.filter((item) => item.condition !== 'GLOBAL');
  if (comparisons.length < 2) return null;
  return (
    <section className="history-comparison" aria-label="Comparación por condición">
      {comparisons.map((item) => (
        <button
          className={item.condition === condition ? 'selected' : ''}
          key={item.condition}
          disabled={disabled}
          onClick={() => updateHistoryQuery({ condition: item.condition })}
        >
          <span className="history-icon-label">
            <span className="history-condition-icon">
              {item.condition === 'REPARADO' ? (
                <Wrench size={18} aria-hidden="true" />
              ) : (
                <Sparkles size={18} aria-hidden="true" />
              )}
            </span>
            {historyConditionLabels[item.condition]}
          </span>
          <strong>{historicalMedian(item.median_km)}</strong>
          <small>{number(item.valid_intervals)} intervalos válidos</small>
        </button>
      ))}
    </section>
  );
}
