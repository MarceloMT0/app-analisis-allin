import { LiquidDetail } from './LiquidConsumption';
import { LiquidRecentOutputs } from './LiquidRecentOutputs';
import {
  clearLiquidDetail,
  liquidOffset,
  readLiquidDetail,
  updateLiquidQuery,
  writeLiquidDetail,
} from './fleetLiquidNavigation';
import type { LiquidOptions, LiquidRow } from './liquidConsumptionApi';

export function FleetLiquidRecent({
  metadata,
  liquidId,
  params,
}: {
  metadata: LiquidOptions;
  liquidId: string;
  params: URLSearchParams;
}) {
  return (
    <LiquidRecentOutputs
      metadata={metadata}
      liquidId={liquidId}
      padron={params.get('recentVehicle') || ''}
      days={params.get('recentDays') === '7' ? '7' : '14'}
      selectedDate={params.get('recentDay') || ''}
      filter={params.get('recentQuery') || ''}
      offset={liquidOffset(params.get('recentOffset'))}
      onLiquid={(liquid) =>
        updateLiquidQuery(
          { liquid, recentDay: null, recentOffset: null, ...clearLiquidDetail },
          false,
        )
      }
      onPadron={(value) =>
        updateLiquidQuery({ recentVehicle: value || null, recentDay: null }, false, true)
      }
      onDays={(value) =>
        updateLiquidQuery(
          { recentDays: value === '14' ? null : value, recentDay: null, recentOffset: null },
          false,
        )
      }
      onDay={(recentDay) => updateLiquidQuery({ recentDay }, false)}
      onFilter={(value) =>
        updateLiquidQuery({ recentQuery: value || null, recentOffset: null }, false)
      }
      onPage={(value) => updateLiquidQuery({ recentOffset: value ? String(value) : null }, false)}
    />
  );
}

function openRecentFromDetail(padron: string) {
  updateLiquidQuery(
    { liquidView: 'recent', recentVehicle: padron, recentDay: null, ...clearLiquidDetail },
    false,
    true,
  );
  window.requestAnimationFrame(() => document.getElementById('liquid-recent-view')?.focus());
}

export function FleetLiquidDetail({
  params,
  padron,
  sites,
  base,
  end,
  row,
  component,
}: {
  params: URLSearchParams;
  padron: string;
  sites: string[];
  base: Record<string, string>;
  end: string;
  row?: LiquidRow;
  component?: string;
}) {
  return (
    <LiquidDetail
      padron={padron}
      sites={sites}
      base={base}
      start={row?.window_start || end}
      onClose={() => updateLiquidQuery(clearLiquidDetail, false)}
      row={row}
      component={component}
      state={readLiquidDetail(params)}
      onStateChange={writeLiquidDetail}
      returnFocusId={row ? 'liquid-bus-' + encodeURIComponent(padron) : undefined}
      onRecent={() => openRecentFromDetail(padron)}
    />
  );
}
