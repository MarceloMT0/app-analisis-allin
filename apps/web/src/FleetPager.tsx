import type { ReactNode } from 'react';
import { number } from './api';
import { fleetPageCaption, fleetPageState, type fleetPageControls } from './listControls';

export function FleetPageBar({
  label,
  caption,
  controls,
  onChange,
  showButtons = true,
  previousIcon,
  nextIcon,
}: {
  label: string;
  caption: string;
  controls: ReturnType<typeof fleetPageControls>;
  onChange: (value: number) => void;
  showButtons?: boolean;
  previousIcon?: ReactNode;
  nextIcon?: ReactNode;
}) {
  return (
    <nav className="pagination" aria-label={label}>
      <span>{caption}</span>
      {showButtons && (
        <div>
          <button
            className="button secondary"
            disabled={controls.previousDisabled}
            onClick={() => onChange(controls.previous)}
          >
            {previousIcon}
            Anterior
          </button>
          <button
            className="button secondary"
            disabled={controls.nextDisabled}
            onClick={() => onChange(controls.next)}
          >
            {nextIcon}
            Siguiente
          </button>
        </div>
      )}
    </nav>
  );
}

export function FleetPager({
  total,
  offset,
  limit,
  busy,
  onChange,
  label,
}: {
  total: number;
  offset: number;
  limit: number;
  busy: boolean;
  onChange: (value: number) => void;
  label: string;
}) {
  const state = fleetPageState(total, offset, limit, busy);
  return (
    <FleetPageBar
      label={label}
      caption={fleetPageCaption(state.range, number(total))}
      controls={state}
      onChange={onChange}
      showButtons={state.showButtons}
    />
  );
}
