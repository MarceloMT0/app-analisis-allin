import { useId, useState } from 'react';
import { useQuery, type UseQueryResult } from '@tanstack/react-query';
import { appApi } from './api';
import { historicalEvidenceQuery } from './dashboardEvidenceQuery';
import { DashboardPager } from './DashboardPager';
import type { VisualRead } from './ExtendedDashboardCard';
import { DashboardTable } from './dashboardVisuals';
import { ErrorBox, Modal } from './ui';

function EvidenceRows({ query }: { query: UseQueryResult<VisualRead> }) {
  if (query.error) return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  if (!query.data) return <p role="status">Consultando eventos…</p>;
  if (!query.data.available) return <p>{query.data.reason}</p>;
  return <DashboardTable data={query.data} />;
}

export function HistoricalDemandEvidence({ params }: { params: string }) {
  const trigger = useId();
  const [open, setOpen] = useState(false);
  const [offset, setOffset] = useState(0);
  const request = historicalEvidenceQuery(params, offset);
  const query = useQuery({
    queryKey: ['analysis-dashboard', 'historical-evidence', request],
    enabled: open,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false,
    queryFn: ({ signal }) => appApi<VisualRead>('/analisis/panel/elemento?' + request, { signal }),
  });
  return (
    <>
      <button
        id={trigger}
        className="text-button"
        onClick={() => {
          setOffset(0);
          setOpen(true);
        }}
      >
        Ver eventos de respaldo
      </button>
      <Modal
        open={open}
        title="Eventos del respaldo histórico"
        description="Ventana efectiva de la familia y componente; incluye nuevos y reparados."
        onClose={() => setOpen(false)}
        closeOnOutside
        wide
        returnFocusId={trigger}
        className="dashboard-data-dialog dashboard-historical"
      >
        <div className="dashboard-local-editor">
          <div
            className="dashboard-dialog-content"
            role="region"
            aria-label="Eventos de respaldo"
            tabIndex={0}
          >
            <EvidenceRows query={query} />
          </div>
          {query.data?.available && (
            <DashboardPager
              total={query.data.total}
              offset={offset}
              busy={query.isFetching}
              onPage={setOffset}
            />
          )}
        </div>
      </Modal>
    </>
  );
}
