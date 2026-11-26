import type { UseQueryResult } from '@tanstack/react-query';
import { ChevronRight } from 'lucide-react';
import { date, number } from './api';
import type { RecordRow } from './Interventions';
import { fleetPageCaption, fleetPageControls, fleetPageRange } from './listControls';
import {
  workConditionLabel,
  workPageSize,
  workStatusLabel,
  type WorkAddressUpdate,
  type WorkHistory,
} from './MaintenanceWorkState';
import { Badge, Empty, ErrorBox } from './ui';

function WorkRow({
  item,
  waiting,
  onOpen,
}: {
  item: RecordRow;
  waiting: boolean;
  onOpen: (id: string) => void;
}) {
  const open = () => onOpen(item.id);
  return (
    <tr
      onClick={() => {
        if (!waiting) open();
      }}
    >
      <td>
        <button
          id={'work-' + item.id}
          className="work-row-trigger"
          disabled={waiting}
          aria-label={`Abrir trabajo de ${item.component} del padrón ${item.padron}`}
          onClick={(event) => {
            event.stopPropagation();
            open();
          }}
        >
          <strong>{item.component}</strong>
        </button>
        <small>{item.system || 'Sin sistema'}</small>
        {item.campaign_name && <small>Campaña · {item.campaign_name}</small>}
      </td>
      <td>
        <strong>Padrón {item.padron}</strong>
      </td>
      <td>{date(item.performed_on)}</td>
      <td>{workConditionLabel(item.condition)}</td>
      <td>
        <Badge>{workStatusLabel(item.is_active)}</Badge>
      </td>
      <td>
        <ChevronRight size={18} aria-hidden="true" />
      </td>
    </tr>
  );
}

function WorkRows({
  items,
  waiting,
  onOpen,
}: {
  items: RecordRow[];
  waiting: boolean;
  onOpen: (id: string) => void;
}) {
  if (!items.length) return <Empty title="No hay trabajos para esta consulta" />;
  return (
    <div className="table-scroll" aria-busy={waiting}>
      <table className="work-table">
        <thead>
          <tr>
            <th>Componente</th>
            <th>Bus</th>
            <th>Fecha</th>
            <th>Trabajo</th>
            <th>Estado</th>
            <th>
              <span className="sr-only">Detalle</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <WorkRow key={item.id} item={item} waiting={waiting} onOpen={onOpen} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function WorkPager({
  data,
  offset,
  waiting,
  update,
}: {
  data: WorkHistory;
  offset: number;
  waiting: boolean;
  update: WorkAddressUpdate;
}) {
  const range = fleetPageRange(data.total, offset, workPageSize);
  const pages = fleetPageControls(offset, workPageSize, waiting, !data.has_more);
  return (
    <nav className="work-pages" aria-label="Páginas de trabajos">
      <span className="muted">
        {range ? fleetPageCaption(range, number(data.total)) : '0 trabajos'}
      </span>
      <div>
        <button
          className="button secondary"
          disabled={pages.previousDisabled}
          onClick={() => update({ workOffset: String(pages.previous) })}
        >
          Anterior
        </button>
        <button
          className="button secondary"
          disabled={pages.nextDisabled}
          onClick={() => update({ workOffset: String(pages.next) })}
        >
          Siguiente
        </button>
      </div>
    </nav>
  );
}

function WorkCount({ total, waiting }: { total: number; waiting: boolean }) {
  return (
    <div className="work-count" role="status">
      {number(total)} {total === 1 ? 'trabajo' : 'trabajos'}
      {waiting && <span className="muted"> · Actualizando…</span>}
    </div>
  );
}

export function MaintenanceWorkList({
  history,
  offset,
  waiting,
  update,
}: {
  history: UseQueryResult<WorkHistory, Error>;
  offset: number;
  waiting: boolean;
  update: WorkAddressUpdate;
}) {
  if (history.error) return <ErrorBox error={history.error} retry={() => void history.refetch()} />;
  if (!history.data) return <Empty title="Cargando trabajos…" />;
  const data = history.data;
  return (
    <>
      <WorkCount total={data.total} waiting={waiting} />
      <WorkRows items={data.items} waiting={waiting} onOpen={(id) => update({ work: id })} />
      <WorkPager data={data} offset={offset} waiting={waiting} update={update} />
    </>
  );
}
