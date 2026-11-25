import { useId, useMemo, useState } from 'react';
import { date } from './api';
import { LiquidChartPlot } from './LiquidChartPlot';
import { LiquidChartTargets } from './LiquidChartTargets';
import { LiquidChartTooltip } from './LiquidChartTooltip';
import {
  dismissChartOnEscape,
  useLiquidChartTooltip,
  useLiquidChartViewport,
} from './liquidChartFocus';
import { liquidChartScale, liquidChartSeries, type LiquidChartPoint } from './liquidChartGeometry';
import type { LiquidHistory } from './liquidConsumptionApi';
import './styles/liquid-chart.css';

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

export { liquidChartSeries as liquidSeries, type LiquidChartPoint };

function monthlyChartPoint({
  date_from,
  date_to,
  partial,
  no_distance_in_month,
  consumption,
}: LiquidHistory['items'][number]): LiquidChartPoint {
  const month = new Date(date_from.slice(0, 7) + '-01T12:00:00Z');
  return {
    key: date_from,
    label: shortMonth.format(month),
    title: longMonth.format(month),
    values: [
      no_distance_in_month ? 0 : consumption.rate_per_15000_km,
      consumption.family_rate.value,
      consumption.fleet_rate.value,
    ],
    detail: 'Al ' + date(date_to) + (partial ? ' · Cierre parcial' : ''),
    noDistance: no_distance_in_month,
    caption: no_distance_in_month
      ? 'Sin recorrido registrado en el mes.'
      : 'Últimos 15.000 km al cierre de este mes.',
    window:
      !no_distance_in_month && consumption.window_start
        ? 'Ventana del bus: ' +
          date(consumption.window_start) +
          ' – ' +
          date(consumption.window_end || date_to)
        : undefined,
    issues: no_distance_in_month ? undefined : consumption.issues,
  };
}

export function ConsumptionChart({ history, unit }: { history: LiquidHistory; unit: string }) {
  const items = useMemo(() => history.items.map(monthlyChartPoint), [history]);
  return <LiquidComparisonChart items={items} padron={history.padron} unit={unit} />;
}

function ChartLegend({ unit, daily }: { unit: string; daily: boolean }) {
  return (
    <figcaption>
      {liquidChartSeries.map(({ name, color }) => (
        <span key={name}>
          <i style={{ background: color }} aria-hidden="true" />
          {name}
        </span>
      ))}
      <small>
        {unit}
        {daily ? '' : ' / 15.000 km'}
      </small>
    </figcaption>
  );
}

function ChartHint({ daily, scrollable }: { daily: boolean; scrollable: boolean }) {
  return (
    <p className="liquid-chart-hint">
      {daily
        ? 'Selecciona un día para ver sus salidas. Con teclado, usa ←, → y Enter.'
        : 'Pasa el cursor o toca un mes para ver sus valores. Con teclado, usa ← y →.'}
      {daily && scrollable && (
        <span className="liquid-chart-swipe"> Desliza para ver más días.</span>
      )}
    </p>
  );
}

type ComparisonProps = {
  items: LiquidChartPoint[];
  padron: string;
  unit: string;
  selectedDate?: string;
  onSelect?: (day: string) => void;
};

function useChartPresentation(items: LiquidChartPoint[], selectedDate?: string) {
  const [focusDate, setFocusDate] = useState<string | null>(null);
  const tooltip = useLiquidChartTooltip(items);
  const selected = items.findIndex((item) => item.key === selectedDate);
  const viewport = useLiquidChartViewport(items, selected);
  const keyboardDate = focusDate || selectedDate;
  const focus = Math.max(
    0,
    items.findIndex((item) => item.key === keyboardDate),
  );
  const highlighted = tooltip.active < 0 ? selected : tooltip.active;
  function focusPoint(item: LiquidChartPoint) {
    setFocusDate(item.key);
    tooltip.setActiveDate(item.key);
  }
  function move(index: number) {
    tooltip.setActiveDate(items[index].key);
    viewport.focusTarget(index);
  }
  return { ...tooltip, ...viewport, focus, highlighted, focusPoint, move };
}

function LiquidChartBody({
  items,
  padron,
  unit,
  selectedDate,
  onSelect,
  tooltipId,
  chart,
}: ComparisonProps & { tooltipId: string; chart: ReturnType<typeof useChartPresentation> }) {
  const daily = Boolean(onSelect);
  const scrollable = items.length > (daily ? 7 : 6);
  const scale = useMemo(() => liquidChartScale(items), [items]);
  const point = items[chart.active];
  if (!items.length)
    return (
      <p className="liquid-chart-hint">
        {daily ? 'Sin días disponibles.' : 'Sin cierres mensuales disponibles.'}
      </p>
    );
  return (
    <>
      <div className="liquid-chart-scroll" ref={chart.scroll}>
        <div className={'liquid-chart-plot ' + (scrollable ? 'many-points' : '')}>
          <LiquidChartPlot
            items={items}
            scale={scale}
            highlighted={chart.highlighted}
            daily={daily}
          />
          <LiquidChartTargets
            items={items}
            x={scale.x}
            selectedDate={selectedDate}
            active={chart.active}
            focus={chart.focus}
            tooltip={tooltipId}
            daily={daily}
            onPreview={(item) => chart.setActiveDate(item.key)}
            onFocus={chart.focusPoint}
            onSelect={(item) => {
              chart.setActiveDate(item.key);
              onSelect?.(item.key);
            }}
            onMove={chart.move}
            setTarget={chart.setTarget}
          />
        </div>
      </div>
      {point && (
        <LiquidChartTooltip
          id={tooltipId}
          point={point}
          padron={padron}
          daily={daily}
          unit={unit}
          align={chart.active < items.length / 2 ? 'right' : 'left'}
        />
      )}
      <ChartHint daily={daily} scrollable={scrollable} />
    </>
  );
}

export function LiquidComparisonChart(props: ComparisonProps) {
  const id = useId();
  const chart = useChartPresentation(props.items, props.selectedDate);
  return (
    <figure
      className="liquid-chart interactive-liquid-chart"
      ref={chart.root}
      onPointerLeave={(event) => {
        if (event.pointerType !== 'touch' && !chart.root.current?.contains(document.activeElement))
          chart.dismiss();
      }}
      onBlur={(event) => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget))
          chart.dismiss();
      }}
      onKeyDown={(event) => {
        if (chart.active >= 0) dismissChartOnEscape(event, chart.dismiss);
      }}
    >
      <ChartLegend unit={props.unit} daily={Boolean(props.onSelect)} />
      <LiquidChartBody {...props} tooltipId={id} chart={chart} />
    </figure>
  );
}
