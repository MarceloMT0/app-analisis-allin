import { useEffect, useId, useMemo, useRef, useState } from 'react';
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
export const liquidSeries = [
  { name: 'Padrón', color: 'var(--accent, #bd481f)' },
  { name: 'Familia', color: '#31826a' },
  { name: 'Flota', color: '#637ea5' },
];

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

export function ConsumptionChart({
  history,
  metric,
  unit,
}: {
  history: LiquidHistory;
  metric: 'rate' | 'quantity';
  unit: string;
}) {
  const items = useMemo(
    () =>
      history.items.map(
        ({ date_from, date_to, partial, no_distance_in_month, consumption }): LiquidChartPoint => ({
          key: date_from,
          label: shortMonth.format(monthDate(date_from)),
          title: longMonth.format(monthDate(date_from)),
          values:
            metric === 'rate'
              ? [
                  no_distance_in_month ? 0 : consumption.rate_per_15000_km,
                  consumption.family_rate.value,
                  consumption.fleet_rate.value,
                ]
              : [
                  consumption.quantity,
                  consumption.family_quantity.value,
                  consumption.fleet_quantity.value,
                ],
          detail: `Al ${date(date_to)}${partial ? ' · Cierre parcial' : ''}`,
          noDistance: metric === 'rate' && no_distance_in_month,
          caption: no_distance_in_month
            ? 'Sin recorrido registrado en el mes.'
            : metric === 'rate'
              ? 'Últimos 15.000 km al cierre de este mes.'
              : 'Cantidad registrada en la ventana.',
          window:
            !no_distance_in_month && consumption.window_start
              ? `Ventana del bus: ${date(consumption.window_start)} – ${date(consumption.window_end || date_to)}`
              : undefined,
          issues: no_distance_in_month ? undefined : consumption.issues,
        }),
      ),
    [history, metric],
  );
  return (
    <LiquidComparisonChart
      items={items}
      padron={history.padron}
      unit={unit}
      rate={metric === 'rate'}
    />
  );
}

export function LiquidComparisonChart({
  items,
  padron,
  unit,
  rate = false,
  selectedDate,
  onSelect,
}: {
  items: LiquidChartPoint[];
  padron: string;
  unit: string;
  rate?: boolean;
  selectedDate?: string;
  onSelect?: (day: string) => void;
}) {
  const [activeDate, setActiveDate] = useState<string | null>(null);
  const [focusDate, setFocusDate] = useState<string | null>(null);
  const root = useRef<HTMLElement>(null),
    scroll = useRef<HTMLDivElement>(null),
    targets = useRef<(HTMLButtonElement | null)[]>([]);
  const id = useId();
  const daily = Boolean(onSelect);
  const active = items.findIndex((item) => item.key === activeDate);
  const selectedIndex = items.findIndex((item) => item.key === selectedDate);
  const highlighted = active < 0 ? selectedIndex : active;
  const scrollable = items.length > (daily ? 7 : 6);
  const focusIndex = Math.max(
    0,
    items.findIndex((item) => item.key === (focusDate || selectedDate)),
  );
  const point = active >= 0 ? items[active] : null;
  useEffect(() => setActiveDate(null), [items]);
  useEffect(() => {
    const viewport = scroll.current,
      target = targets.current[selectedIndex];
    if (!viewport || !target) return;
    const left = target.offsetLeft,
      right = left + target.offsetWidth;
    if (left < viewport.scrollLeft) viewport.scrollLeft = left;
    else if (right > viewport.scrollLeft + viewport.clientWidth)
      viewport.scrollLeft = right - viewport.clientWidth;
  }, [items, selectedIndex]);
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
  const series = liquidSeries.map((s, index) => ({
    ...s,
    values: items.map((p) => p.values[index]),
  }));
  const values = items.flatMap((p) => p.values.filter((value): value is number => value !== null));
  const max = Math.max(1, ...values);
  const min = Math.min(0, ...values);
  const x = (index: number) => (items.length === 1 ? 355 : 55 + (index * 600) / (items.length - 1));
  const y = (value: number) => 190 - ((value - min) / (max - min)) * 160;
  function move(index: number) {
    setActiveDate(items[index].key);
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
          {rate ? ' / 15.000 km' : ''}
        </small>
      </figcaption>
      {items.length ? (
        <>
          <div className="liquid-chart-scroll" ref={scroll}>
            <div className={`liquid-chart-plot ${scrollable ? 'many-points' : ''}`}>
              <svg
                viewBox="0 0 710 230"
                role="img"
                aria-label={`Evolución ${daily ? 'diaria' : 'mensual'} del padrón, su familia y la flota`}
              >
                <text x="2" y="30">
                  {number.format(max)}
                </text>
                <text x="25" y={y(0) + 4}>
                  0
                </text>
                {min < 0 && (
                  <text x="2" y="194">
                    {number.format(min)}
                  </text>
                )}
                <line x1="55" y1={y(0)} x2="655" y2={y(0)} stroke="currentColor" opacity=".2" />
                {highlighted >= 0 && (
                  <line
                    className="liquid-chart-guide"
                    x1={x(highlighted)}
                    x2={x(highlighted)}
                    y1="20"
                    y2="190"
                    stroke="currentColor"
                    strokeDasharray="4 3"
                    vectorEffect="non-scaling-stroke"
                  />
                )}
                {series.map((s, seriesIndex) => (
                  <g key={s.name}>
                    {s.values.map((value, index) => {
                      if (value === null) return null;
                      const noDistance = seriesIndex === 0 && items[index].noDistance;
                      const previous = index > 0 ? s.values[index - 1] : null;
                      const previousWithoutDistance =
                        seriesIndex === 0 && items[index - 1]?.noDistance;
                      return (
                        <g key={items[index].key}>
                          {previous !== null && !noDistance && !previousWithoutDistance && (
                            <line
                              x1={x(index - 1)}
                              y1={y(previous)}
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
                            r={highlighted === index ? 6 : 4}
                            fill={noDistance ? 'var(--surface, white)' : s.color}
                            stroke={highlighted === index && !noDistance ? 'white' : s.color}
                            strokeWidth={noDistance || highlighted === index ? 2 : 0}
                            vectorEffect="non-scaling-stroke"
                          />
                        </g>
                      );
                    })}
                  </g>
                ))}
              </svg>
              <div
                className="liquid-chart-targets"
                role="group"
                aria-label={`Consultar valores por ${daily ? 'día' : 'mes'}`}
              >
                {items.map((item, index) => {
                  const left = index === 0 ? 0 : (x(index - 1) + x(index)) / 2,
                    right = index === items.length - 1 ? 710 : (x(index) + x(index + 1)) / 2;
                  return (
                    <button
                      key={item.key}
                      type="button"
                      className="liquid-chart-target"
                      ref={(node) => {
                        targets.current[index] = node;
                      }}
                      style={{
                        left: `${(left / 710) * 100}%`,
                        width: `${((right - left) / 710) * 100}%`,
                      }}
                      aria-label={`Consultar ${item.title}`}
                      aria-pressed={daily ? selectedDate === item.key : undefined}
                      aria-describedby={active === index ? id : undefined}
                      tabIndex={focusIndex === index ? 0 : -1}
                      onPointerEnter={(event) => {
                        if (event.pointerType !== 'touch') setActiveDate(item.key);
                      }}
                      onFocus={() => {
                        setFocusDate(item.key);
                        setActiveDate(item.key);
                      }}
                      onClick={() => {
                        setActiveDate(item.key);
                        onSelect?.(item.key);
                      }}
                      onKeyDown={(event) => {
                        const next =
                          event.key === 'ArrowRight'
                            ? Math.min(items.length - 1, index + 1)
                            : event.key === 'ArrowLeft'
                              ? Math.max(0, index - 1)
                              : event.key === 'Home'
                                ? 0
                                : event.key === 'End'
                                  ? items.length - 1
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
                        {item.label}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
          {point && (
            <div
              id={id}
              role="tooltip"
              onPointerDown={(event) => event.preventDefault()}
              className={`liquid-chart-tip ${active < items.length / 2 ? 'align-right' : 'align-left'}`}
            >
              <strong>{point.title}</strong>
              {point.detail && <small>{point.detail}</small>}
              <dl>
                {series.map((s, index) => (
                  <div key={s.name}>
                    <dt>
                      <i style={{ background: s.color }} aria-hidden="true" />
                      {index === 0 ? `Padrón ${padron}` : `Prom. ${s.name.toLowerCase()}`}
                    </dt>
                    <dd>
                      {s.values[active] === null
                        ? index === 0
                          ? daily
                            ? 'Cantidad por revisar'
                            : 'Sin tasa comparable'
                          : 'Referencia insuficiente'
                        : `${number.format(s.values[active]!)} ${unit}`}
                    </dd>
                  </div>
                ))}
              </dl>
              {point.caption && <p>{point.caption}</p>}
              {point.window && <small>{point.window}</small>}
              {!!point.issues?.length && (
                <p className="liquid-excess">{point.issues.join(' · ')}</p>
              )}
            </div>
          )}
          <p className="liquid-chart-hint">
            {daily
              ? 'Selecciona un día para ver sus salidas. Con teclado, usa ←, → y Enter.'
              : 'Pasa el cursor o toca un mes para ver sus valores. Con teclado, usa ← y →.'}
            {daily && scrollable && (
              <span className="liquid-chart-swipe"> Desliza para ver más días.</span>
            )}
          </p>
        </>
      ) : (
        <p className="liquid-chart-hint">
          {daily ? 'Sin días disponibles.' : 'Sin cierres mensuales disponibles.'}
        </p>
      )}
    </figure>
  );
}
