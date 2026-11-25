import type { ReactNode } from 'react';
import type { UseQueryResult } from '@tanstack/react-query';
import type { VisualRead } from './ExtendedDashboardCard';
import { DashboardTable, exportPage } from './dashboardVisuals';
import { ErrorBox, Modal } from './ui';

type CardDataProps = {
  title: string;
  sampleLabel: string;
  pager: ReactNode;
  evidence?: ReactNode;
  onOrigin?: () => void;
};

function CardDataTable({
  data,
  title,
  sampleLabel,
  pager,
  evidence,
  onOrigin,
}: CardDataProps & { data: VisualRead }) {
  return (
    <div className="dashboard-local-editor">
      <p>
        {data.sample} {sampleLabel} · {data.unit || 'Conteo'}
      </p>
      <div
        className="dashboard-dialog-content"
        role="region"
        aria-label={`Datos de ${title}`}
        tabIndex={0}
      >
        <DashboardTable data={data} />
        {data.warnings.map((warning) => (
          <p key={warning}>{warning}</p>
        ))}
      </div>
      {pager}
      <div className="header-actions">
        {evidence}
        <button className="button secondary" onClick={() => exportPage(data, title)}>
          Descargar esta página CSV
        </button>
        {onOrigin && (
          <button className="text-button" onClick={onOrigin}>
            Abrir consulta de origen
          </button>
        )}
      </div>
    </div>
  );
}

function CardDataContents({
  query,
  ...table
}: CardDataProps & { query: UseQueryResult<VisualRead> }) {
  if (query.error) return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  if (!query.data) return <p role="status">Consultando datos…</p>;
  if (!query.data.available)
    return <p role="status">{query.data.reason || 'Datos no disponibles para esta consulta'}</p>;
  return <CardDataTable data={query.data} {...table} />;
}

export function ExtendedCardDataDialog({
  open,
  onClose,
  query,
  triggerId,
  historical,
  ...table
}: CardDataProps & {
  open: boolean;
  onClose: () => void;
  query: UseQueryResult<VisualRead>;
  triggerId: string;
  historical: boolean;
}) {
  return (
    <Modal
      open={open}
      title={table.title}
      description={query.data?.context || ''}
      onClose={onClose}
      closeOnOutside
      wide
      returnFocusId={triggerId}
      className={'dashboard-data-dialog' + (historical ? ' dashboard-historical' : '')}
    >
      <CardDataContents query={query} {...table} />
    </Modal>
  );
}
