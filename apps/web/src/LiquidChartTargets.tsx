import type { RefCallback } from 'react';
import { liquidChartBand, liquidChartKey, type LiquidChartPoint } from './liquidChartGeometry';

function LiquidChartTarget({
  item,
  register,
  band,
  tooltipId,
  focusable,
  selected,
  onPreview,
  onFocus,
  onSelect,
  onKey,
}: {
  item: LiquidChartPoint;
  register: RefCallback<HTMLButtonElement>;
  band: ReturnType<typeof liquidChartBand>;
  tooltipId?: string;
  focusable: boolean;
  selected?: boolean;
  onPreview: () => void;
  onFocus: () => void;
  onSelect: () => void;
  onKey: (key: string) => boolean;
}) {
  return (
    <button
      type="button"
      className="liquid-chart-target"
      ref={register}
      style={{ left: band.left + '%', width: band.width + '%' }}
      aria-label={`Consultar ${item.title}`}
      aria-pressed={selected}
      aria-describedby={tooltipId}
      tabIndex={focusable ? 0 : -1}
      onPointerEnter={(event) => {
        if (event.pointerType !== 'touch') onPreview();
      }}
      onFocus={onFocus}
      onClick={onSelect}
      onKeyDown={(event) => {
        if (!onKey(event.key)) return;
        event.preventDefault();
        event.stopPropagation();
      }}
    >
      <span aria-hidden="true" style={{ left: band.label + '%' }}>
        {item.label}
      </span>
    </button>
  );
}

export function LiquidChartTargets({
  items,
  x,
  selectedDate,
  active,
  focus,
  tooltip,
  daily,
  onPreview,
  onFocus,
  onSelect,
  onMove,
  setTarget,
}: {
  items: LiquidChartPoint[];
  x: (index: number) => number;
  selectedDate?: string;
  active: number;
  focus: number;
  tooltip: string;
  daily: boolean;
  onPreview: (item: LiquidChartPoint) => void;
  onFocus: (item: LiquidChartPoint) => void;
  onSelect: (item: LiquidChartPoint) => void;
  onMove: (index: number) => void;
  setTarget: (index: number, target: HTMLButtonElement | null) => void;
}) {
  return (
    <div
      className="liquid-chart-targets"
      role="group"
      aria-label={`Consultar valores por ${daily ? 'día' : 'mes'}`}
    >
      {items.map((item, index) => (
        <LiquidChartTarget
          key={item.key}
          item={item}
          register={(node) => setTarget(index, node)}
          band={liquidChartBand(index, items.length, x)}
          focusable={focus === index}
          selected={daily ? selectedDate === item.key : undefined}
          tooltipId={active === index ? tooltip : undefined}
          onPreview={() => onPreview(item)}
          onFocus={() => onFocus(item)}
          onSelect={() => onSelect(item)}
          onKey={(key) => {
            const next = liquidChartKey(key, index, items.length);
            if (next === null) return false;
            onMove(next);
            return true;
          }}
        />
      ))}
    </div>
  );
}
