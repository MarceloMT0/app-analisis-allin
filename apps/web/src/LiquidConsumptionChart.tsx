import { useEffect, useId, useRef, useState } from 'react';
import { date } from './api';
import type { LiquidHistory } from './liquidConsumptionApi';
import './styles/liquid-chart.css';

const number = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 2 });
const longMonth = new Intl.DateTimeFormat('es-PE', {
  month: 'long',
  year: 'numeric',
  timeZone: 'UTC',
});
const shortMonth = new Intl.DateTimeFormat('es-PE', {
  month: 'short',
  year: '2-digit',
  timeZone: 'UTC',
});
const monthDate = (value: string) => new Date(value.slice(0, 7) + '-01T12:00:00Z');

export function ConsumptionChart({
  history,
  metric,
  unit,
}: {
  history: LiquidHistory;
  metric: 'rate' | 'quantity';
  unit: string;
}) {
  const [activeDate, setActiveDate] = useState<string | null>(null);
  const [focusDate, setFocusDate] = useState<string | null>(null);
  const root = useRef<HTMLElement>(null),
    targets = useRef<(HTMLButtonElement | null)[]>([]);
  const id = useId();
  const active = history.items.findIndex((item) => item.date_from === activeDate);
  const focusIndex = Math.max(
    0,
    history.items.findIndex((item) => item.date_from === focusDate),
  );
  const month = active >= 0 ? history.items[active] : null;
  useEffect(() => setActiveDate(null), [history]);
  useEffect(() => {
    if (active < 0) return;
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setActiveDate(null);
    };
    document.addEventListener('pointerdown', outside);
    const escape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        event.stopPropagation();
        setActiveDate(null);
      }
    };
    document.addEventListener('keydown', escape);
    const blur = () => setActiveDate(null);
    window.addEventListener('blur', blur);
    return () => {
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('keydown', escape);
      window.removeEventListener('blur', blur);
    };
  }, [active]);
  const series = [
    {
      name: 'Padrón',
      color: 'var(--accent, #bd481f)',
      values: history.items.map((m) =>
        metric === 'rate' ? m.consumption.rate_per_15000_km : m.consumption.quantity,
      ),
    },
    {
      name: 'Familia',
      color: '#31826a',
      values: history.items.map(
        (m) => m.consumption[metric === 'rate' ? 'family_rate' : 'family_quantity'].value,
      ),
    },
    {
      name: 'Flota',
      color: '#637ea5',
      values: history.items.map(
        (m) => m.consumption[metric === 'rate' ? 'fleet_rate' : 'fleet_quantity'].value,
      ),
    },
  ];
  const max = Math.max(
    1,
    ...series.flatMap((s) => s.values.filter((value): value is number => value !== null)),
  );
  const x = (index: number) =>
    history.items.length === 1 ? 355 : 55 + (index * 600) / (history.items.length - 1);
  const y = (value: number) => 190 - (value / max) * 160;
  function move(index: number) {
    setActiveDate(history.items[index].date_from);
    targets.current[index]?.focus({ preventScroll: true });
    targets.current[index]?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }
  return (
    <figure
      className="liquid-chart interactive-liquid-chart"
      ref={root}
      onPointerLeave={(event) => {
        if (event.pointerType !== 'touch' && !root.current?.contains(document.activeElement))
          setActiveDate(null);
      }}
      onBlur={(event) => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget))
          setActiveDate(null);
      }}
      onKeyDown={(event) => {
        if (event.key === 'Escape' && active >= 0) {
          event.preventDefault();
          event.stopPropagation();
          setActiveDate(null);
        }
      }}
    >
      <figcaption>
        {series.map((s) => (
          <span key={s.name}>
            <i style={{ background: s.color }} aria-hidden="true" />
            {s.name}
          </span>
        ))}
        <small>
          {unit}
          {metric === 'rate' ? ' / 15.000 km' : ''}
        </small>
      </figcaption>
      {history.items.length ? (
        <>
          <div className="liquid-chart-scroll">
            <div className={`liquid-chart-plot ${history.items.length > 6 ? 'many-months' : ''}`}>
              <svg
                viewBox="0 0 710 230"
                role="img"
                aria-label="Evolución mensual del padrón, su familia y la flota"
              >
                <text x="2" y="30">
                  {number.format(max)}
                </text>
                <text x="25" y="194">
                  0
                </text>
                <line x1="55" y1="190" x2="655" y2="190" stroke="currentColor" opacity=".2" />
                {active >= 0 && (
                  <line
                    className="liquid-chart-guide"
                    x1={x(active)}
                    x2={x(active)}
                    y1="20"
                    y2="190"
                    stroke="currentColor"
                    strokeDasharray="4 3"
                    vectorEffect="non-scaling-stroke"
                  />
                )}
                {series.map((s) => (
                  <g key={s.name}>
                    {s.values.map((value, index) =>
                      value === null ? null : (
                        <g key={history.items[index].date_from}>
                          {index > 0 && s.values[index - 1] !== null && (
                            <line
                              x1={x(index - 1)}
                              y1={y(s.values[index - 1]!)}
                              x2={x(index)}
                              y2={y(value)}
                              stroke={s.color}
                              strokeWidth="2"
                              vectorEffect="non-scaling-stroke"
                            />
                          )}
                          <circle
                            cx={x(index)}
                            cy={y(value)}
                            r={active === index ? 6 : 4}
                            fill={s.color}
                            stroke={active === index ? 'white' : s.color}
                            strokeWidth={active === index ? 2 : 0}
                            vectorEffect="non-scaling-stroke"
                          />
                        </g>
                      ),
                    )}
                  </g>
                ))}
              </svg>
              <div
                className="liquid-chart-targets"
                role="group"
                aria-label="Consultar valores por mes"
              >
                {history.items.map((item, index) => {
                  const left = index === 0 ? 0 : (x(index - 1) + x(index)) / 2,
                    right =
                      index === history.items.length - 1 ? 710 : (x(index) + x(index + 1)) / 2;
                  return (
                    <button
                      key={item.date_from}
                      type="button"
                      className="liquid-chart-target"
                      ref={(node) => {
                        targets.current[index] = node;
                      }}
                      style={{
                        left: `${(left / 710) * 100}%`,
                        width: `${((right - left) / 710) * 100}%`,
                      }}
                      aria-label={`Consultar ${longMonth.format(monthDate(item.date_from))}`}
                      aria-describedby={active === index ? id : undefined}
                      tabIndex={focusIndex === index ? 0 : -1}
                      onPointerEnter={(event) => {
                        if (event.pointerType !== 'touch') setActiveDate(item.date_from);
                      }}
                      onFocus={() => {
                        setFocusDate(item.date_from);
                        setActiveDate(item.date_from);
                      }}
                      onClick={() => setActiveDate(item.date_from)}
                      onKeyDown={(event) => {
                        const next =
                          event.key === 'ArrowRight'
                            ? Math.min(history.items.length - 1, index + 1)
                            : event.key === 'ArrowLeft'
                              ? Math.max(0, index - 1)
                              : event.key === 'Home'
                                ? 0
                                : event.key === 'End'
                                  ? history.items.length - 1
                                  : null;
                        if (next !== null) {
                          event.preventDefault();
                          event.stopPropagation();
                          move(next);
                        }
                      }}
                    >
                      <span
                        aria-hidden="true"
                        style={{ left: `${((x(index) - left) / (right - left)) * 100}%` }}
                      >
                        {shortMonth.format(monthDate(item.date_from))}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
          {month && (
            <div
              id={id}
              role="tooltip"
              onPointerDown={(event) => event.preventDefault()}
              className={`liquid-chart-tip ${active < history.items.length / 2 ? 'align-right' : 'align-left'}`}
            >
              <strong>{longMonth.format(monthDate(month.date_from))}</strong>
              <small>
                Al {date(month.date_to)}
                {month.partial ? ' · Cierre parcial' : ''}
              </small>
              <dl>
                {series.map((s, index) => (
                  <div key={s.name}>
                    <dt>
                      <i style={{ background: s.color }} aria-hidden="true" />
                      {index === 0 ? `Padrón ${history.padron}` : `Prom. ${s.name.toLowerCase()}`}
                    </dt>
                    <dd>
                      {s.values[active] === null
                        ? index === 0
                          ? 'Sin tasa comparable'
                          : 'Referencia insuficiente'
                        : `${number.format(s.values[active]!)} ${unit}`}
                    </dd>
                  </div>
                ))}
              </dl>
              <p>
                {metric === 'rate'
                  ? 'Últimos 15.000 km al cierre de este mes.'
                  : 'Cantidad registrada en la ventana.'}
              </p>
              {month.consumption.window_start && (
                <small>
                  Ventana del bus: {date(month.consumption.window_start)} –{' '}
                  {date(month.consumption.window_end || month.date_to)}
                </small>
              )}
              {month.consumption.issues.length > 0 && (
                <p className="liquid-excess">{month.consumption.issues.join(' · ')}</p>
              )}
            </div>
          )}
          <p className="liquid-chart-hint">
            Pasa el cursor o toca un mes para ver sus valores. Con teclado, usa ← y →.
          </p>
        </>
      ) : (
        <p className="liquid-chart-hint">Sin cierres mensuales disponibles.</p>
      )}
    </figure>
  );
}
