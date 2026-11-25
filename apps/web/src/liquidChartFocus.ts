import { useCallback, useEffect, useRef, useState, type RefObject } from 'react';
import type { LiquidChartPoint } from './liquidChartGeometry';

type EscapeEvent = Pick<KeyboardEvent, 'key' | 'preventDefault' | 'stopPropagation'>;

export function dismissChartOnEscape(event: EscapeEvent, dismiss: () => void) {
  if (event.key !== 'Escape') return;
  event.preventDefault();
  event.stopPropagation();
  dismiss();
}

function useDismissChartTooltip(
  showing: boolean,
  root: RefObject<HTMLElement | null>,
  dismiss: () => void,
) {
  useEffect(() => {
    if (!showing) return;
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) dismiss();
    };
    const escape = (event: KeyboardEvent) => dismissChartOnEscape(event, dismiss);
    document.addEventListener('pointerdown', outside);
    document.addEventListener('keydown', escape);
    window.addEventListener('blur', dismiss);
    return () => {
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('keydown', escape);
      window.removeEventListener('blur', dismiss);
    };
  }, [showing, root, dismiss]);
}

export function useLiquidChartTooltip(items: LiquidChartPoint[]) {
  const root = useRef<HTMLElement>(null);
  const [activeDate, setActiveDate] = useState<string | null>(null);
  const active = items.findIndex((item) => item.key === activeDate);
  const dismiss = useCallback(() => setActiveDate(null), []);
  useEffect(dismiss, [items, dismiss]);
  useDismissChartTooltip(active >= 0, root, dismiss);
  return { root, active, dismiss, setActiveDate };
}

export function useLiquidChartViewport(items: LiquidChartPoint[], selectedIndex: number) {
  const scroll = useRef<HTMLDivElement>(null);
  const targets = useRef<(HTMLButtonElement | null)[]>([]);
  useEffect(() => {
    const viewport = scroll.current;
    const target = targets.current[selectedIndex];
    if (!viewport || !target) return;
    const left = target.offsetLeft;
    const right = left + target.offsetWidth;
    if (left < viewport.scrollLeft) viewport.scrollLeft = left;
    else if (right > viewport.scrollLeft + viewport.clientWidth)
      viewport.scrollLeft = right - viewport.clientWidth;
  }, [items, selectedIndex]);
  return {
    scroll,
    setTarget: (index: number, target: HTMLButtonElement | null) => {
      targets.current[index] = target;
    },
    focusTarget: (index: number) => {
      targets.current[index]?.focus({ preventScroll: true });
      targets.current[index]?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    },
  };
}
