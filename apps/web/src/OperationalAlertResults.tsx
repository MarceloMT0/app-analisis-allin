import type { UseQueryResult } from '@tanstack/react-query';
import { ChevronRight } from 'lucide-react';
import { alertKinds, type SevereAlert } from './alertsApi';
import { alertLabels, date, number, type AlertStatus } from './api';
import { fleetPageCaption, fleetPageState } from './listControls';
import { alertRowMetric } from './operationalAlertMetrics';
import { alertPageSize } from './operationalAlertRequest';
import { Empty, ErrorBox } from './ui';

export function AlertAttentionBadge({ status }: { status: AlertStatus }) {
  return (
    <span className={`component-status ${status === 'pending' ? 'pending' : 'correct'}`}>
      {alertLabels[status]}
    </span>
  );
}

function AlertResultRow({
  item,
  disabled,
  onOpen,
}: {
  item: SevereAlert;
  disabled: boolean;
  onOpen: (id: string) => void;
}) {
  return (
    <button
      className="sa-row"
      id={`alert-${item.id}`}
      disabled={disabled}
      onClick={() => onOpen(item.id)}
    >
      <div>
        <strong>{item.component}</strong>
        <span>Padrón {item.padron}</span>
        <small>{item.family}</small>
      </div>
      <div>
        <span className="sa-kind">{alertKinds[item.kind]}</span>
        <strong>{alertRowMetric(item)}</strong>
        <small>{date(item.event_date)}</small>
      </div>
      <div>
        <AlertAttentionBadge status={item.status} />
        {item.persists && <small>La condición persiste</small>}
        {item.condition_state === 'indeterminate' && <small>Sin datos para confirmar</small>}
        {item.condition_state === 'not_detected' && <small>Ya no cumple el criterio</small>}
      </div>
      <ChevronRight size={18} aria-hidden="true" />
    </button>
  );
}

function AlertResultRows({
  items,
  fetching,
  disabled,
  onOpen,
}: {
  items: SevereAlert[];
  fetching: boolean;
  disabled: boolean;
  onOpen: (id: string) => void;
}) {
  if (!items.length) return <Empty title="Sin alertas con estos filtros" />;
  return (
    <>
      <div className="sa-list-header" aria-hidden="true">
        <span>Componente / bus</span>
        <span>Motivo</span>
        <span>Atención</span>
      </div>
      <div className="sa-list" aria-busy={fetching}>
        {items.map((item) => (
          <AlertResultRow key={item.id} item={item} disabled={disabled} onOpen={onOpen} />
        ))}
      </div>
    </>
  );
}

function AlertResultsPager({
  offset,
  total,
  busy,
  onPage,
}: {
  offset: number;
  total: number;
  busy: boolean;
  onPage: (offset: number) => void;
}) {
  if (!total) return null;
  const pager = fleetPageState(total, offset, alertPageSize, busy);
  return (
    <nav className="sa-pagination" aria-label="Páginas de alertas">
      <span>{fleetPageCaption(pager.range, number(total))}</span>
      <div>
        <button
          className="button secondary"
          disabled={pager.previousDisabled}
          onClick={() => onPage(pager.previous)}
        >
          Anterior
        </button>
        <button
          className="button secondary"
          disabled={pager.nextDisabled}
          onClick={() => onPage(pager.next)}
        >
          Siguiente
        </button>
      </div>
    </nav>
  );
}

export function OperationalAlertResults({
  query,
  offset,
  searchPending,
  onOpen,
  onPage,
}: {
  query: UseQueryResult<{ items: SevereAlert[]; total: number }>;
  offset: number;
  searchPending: boolean;
  onOpen: (id: string) => void;
  onPage: (offset: number) => void;
}) {
  if (query.error) return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  if (!query.data) return <Empty title="Cargando casos…" />;
  return (
    <>
      <AlertResultRows
        items={query.data.items}
        fetching={query.isFetching}
        disabled={query.isPlaceholderData || searchPending}
        onOpen={onOpen}
      />
      <AlertResultsPager
        offset={offset}
        total={query.data.total}
        busy={query.isFetching}
        onPage={onPage}
      />
    </>
  );
}
