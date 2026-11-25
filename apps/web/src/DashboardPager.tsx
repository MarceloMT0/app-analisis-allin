import { fleetPageCaption, fleetPageState } from './listControls';

export const dashboardPageSize = 25;

export function DashboardPager({
  total,
  offset,
  busy,
  onPage,
  pageSize = dashboardPageSize,
  previousLabel = 'Anterior',
  nextLabel = 'Siguiente',
  compact = false,
}: {
  total: number;
  offset: number;
  busy: boolean;
  onPage: (offset: number) => void;
  pageSize?: number;
  previousLabel?: string;
  nextLabel?: string;
  compact?: boolean;
}) {
  const page = fleetPageState(total, offset, pageSize, busy);
  const Caption = compact ? 'small' : 'span';
  return (
    <div className={compact ? 'header-actions' : 'dashboard-pages'}>
      <button
        className="button secondary"
        disabled={page.previousDisabled}
        onClick={() => onPage(page.previous)}
      >
        {previousLabel}
      </button>
      <Caption>{total === 0 ? '0–0 de 0' : fleetPageCaption(page.range, String(total))}</Caption>
      <button
        className="button secondary"
        disabled={page.nextDisabled}
        onClick={() => onPage(page.next)}
      >
        {nextLabel}
      </button>
    </div>
  );
}
