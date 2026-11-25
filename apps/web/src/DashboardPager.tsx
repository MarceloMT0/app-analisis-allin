import { fleetPageCaption, fleetPageState } from './listControls';

export const dashboardPageSize = 25;

export function DashboardPager({
  total,
  offset,
  busy,
  onPage,
}: {
  total: number;
  offset: number;
  busy: boolean;
  onPage: (offset: number) => void;
}) {
  const page = fleetPageState(total, offset, dashboardPageSize, busy);
  return (
    <div className="dashboard-pages">
      <button
        className="button secondary"
        disabled={page.previousDisabled}
        onClick={() => onPage(page.previous)}
      >
        Anterior
      </button>
      <span>{total === 0 ? '0–0 de 0' : fleetPageCaption(page.range, String(total))}</span>
      <button
        className="button secondary"
        disabled={page.nextDisabled}
        onClick={() => onPage(page.next)}
      >
        Siguiente
      </button>
    </div>
  );
}
