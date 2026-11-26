import { ChevronRight } from 'lucide-react';
import { date } from './api';
import { Badge, Empty, ErrorBox } from './ui';
import type { RecordRow } from './Interventions';
import type { CampaignRoute, CampaignUpdate, useCampaignHistory } from './MaintenanceCampaignRead';
import { CampaignPages, CampaignSearch } from './MaintenanceCampaignShared';
import { workConditionLabel, workStatusLabel } from './MaintenanceWorkState';

type HistoryControls = { historyBusy: boolean; openWork: (id: string) => void };
type HistoryProps = { route: CampaignRoute; update: CampaignUpdate } & ReturnType<
  typeof useCampaignHistory
> &
  HistoryControls;

function CampaignHistoryFilters({ route, update }: Pick<HistoryProps, 'route' | 'update'>) {
  const { historyQuery, historyStatus, historyPadron } = route;
  return (
    <div className="campaign-history-filters">
      <CampaignSearch
        label="Buscar en el historial"
        value={historyQuery}
        placeholder="Padrón, componente u observación…"
        onChange={(query) =>
          update({ campaignHistoryQuery: query, campaignHistoryOffset: '' }, true)
        }
      />
      <label>
        Estado
        <select
          value={historyStatus}
          onChange={(event) =>
            update({
              campaignHistoryStatus: event.target.value,
              campaignHistoryOffset: '',
            })
          }
        >
          <option value="all">Todos</option>
          <option value="active">Registrados</option>
          <option value="voided">Anulados</option>
        </select>
      </label>
      {historyPadron && (
        <button
          className="text-button"
          onClick={() => update({ campaignHistoryPadron: '', campaignHistoryOffset: '' })}
        >
          Padrón {historyPadron} ×
        </button>
      )}
    </div>
  );
}

function CampaignHistoryRow({ row, historyBusy, openWork }: { row: RecordRow } & HistoryControls) {
  return (
    <tr
      onClick={() => {
        if (!historyBusy) openWork(row.id);
      }}
    >
      <td>
        <button
          className="campaign-row-button"
          aria-label={`Abrir trabajo de ${row.component} del padrón ${row.padron}`}
          disabled={historyBusy}
          onClick={(event) => {
            event.stopPropagation();
            openWork(row.id);
          }}
        >
          Padrón {row.padron}
        </button>
      </td>
      <td>
        <strong>{row.component}</strong>
        <small>{row.system || 'Sin sistema'}</small>
      </td>
      <td>{date(row.performed_on)}</td>
      <td>{workConditionLabel(row.condition)}</td>
      <td>
        <Badge>{workStatusLabel(row.is_active)}</Badge>
      </td>
      <td>
        <ChevronRight size={17} />
      </td>
    </tr>
  );
}

function CampaignHistoryRows({
  items,
  historyBusy,
  openWork,
}: { items: RecordRow[] } & HistoryControls) {
  if (!items.length) return <Empty title="Sin trabajos para esta consulta" />;
  return (
    <div className="table-scroll">
      <table className="campaign-table">
        <thead>
          <tr>
            <th>Bus</th>
            <th>Componente</th>
            <th>Fecha</th>
            <th>Trabajo</th>
            <th>Estado</th>
            <th aria-label="Detalle" />
          </tr>
        </thead>
        <tbody>
          {items.map((row) => (
            <CampaignHistoryRow
              key={row.id}
              row={row}
              historyBusy={historyBusy}
              openWork={openWork}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CampaignHistoryResults({ route, update, history, historyBusy, openWork }: HistoryProps) {
  if (history.error) return <ErrorBox error={history.error} retry={() => void history.refetch()} />;
  const page = history.data;
  if (!page) return <Empty title="Cargando historial…" />;
  return (
    <>
      <CampaignHistoryRows items={page.items} historyBusy={historyBusy} openWork={openWork} />
      <CampaignPages
        offset={route.historyOffset}
        total={page.total}
        busy={historyBusy}
        onChange={(value) => update({ campaignHistoryOffset: String(value) })}
      />
    </>
  );
}

export function MaintenanceCampaignHistory(props: HistoryProps) {
  return (
    <>
      <CampaignHistoryFilters route={props.route} update={props.update} />
      <CampaignHistoryResults {...props} />
    </>
  );
}
