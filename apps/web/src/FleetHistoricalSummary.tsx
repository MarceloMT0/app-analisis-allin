import { BusFront, Gauge, History, Info, Sparkles, Wrench } from 'lucide-react';
import { useId, useRef, useState } from 'react';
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
import { useOutsidePointer } from './useOutsidePointer';

function LiquidIntervalLabel() {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLSpanElement>(null);
  const id = useId();
  useOutsidePointer(open, root, setOpen);
  return (
    <span
      className="history-icon-label history-liquid-label"
      ref={root}
      onPointerLeave={() => {
        if (!root.current?.contains(document.activeElement)) setOpen(false);
      }}
      onBlur={() => setOpen(false)}
      onKeyDown={(event) => {
        if (event.key === 'Escape') setOpen(false);
      }}
    >
      <History size={18} aria-hidden="true" />
      <span>Intervalo entre salidas · mediana</span>
      <button
        type="button"
        className="icon-button history-liquid-info"
        aria-label="Cómo se cuentan los intervalos de líquidos"
        aria-describedby={open ? id : undefined}
        onPointerEnter={(event) => {
          if (event.pointerType !== 'touch') setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onClick={() => setOpen(true)}
      >
        <Info size={16} aria-hidden="true" />
      </button>
      {open && (
        <span id={id} className="history-liquid-tip" role="tooltip">
          En líquidos, el intervalo incluye cambios y rellenos. Muestra los kilómetros entre salidas
          de almacén. La duración y el consumo real del líquido requieren otras mediciones.
        </span>
      )}
    </span>
  );
}

export function HistoricalHeadline({ data }: { data: HistoricalLifePanel }) {
  const { summary } = data;
  return (
    <div className="history-summary">
      <div>
        {summary.metric_kind === 'output_interval' ? (
          <LiquidIntervalLabel />
        ) : (
          <span className="history-icon-label">
            <History size={18} aria-hidden="true" />
            Duración observada · mediana
          </span>
        )}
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
