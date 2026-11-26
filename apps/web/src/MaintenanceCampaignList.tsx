import { ChevronRight } from 'lucide-react';
import { date, number } from './api';
import { Empty, ErrorBox } from './ui';
import type {
  CampaignPageRead,
  CampaignRoute,
  CampaignSummary,
  CampaignUpdate,
} from './MaintenanceCampaignRead';
import { CampaignPages, CampaignSearch } from './MaintenanceCampaignShared';

type ListControls = { listBusy: boolean; openCampaign: (id: string) => void };

function CampaignListRow({ row, listBusy, openCampaign }: { row: CampaignSummary } & ListControls) {
  return (
    <tr
      onClick={() => {
        if (!listBusy) openCampaign(row.id);
      }}
    >
      <td>
        <button
          id={'campaign-' + row.id}
          className="campaign-row-button"
          disabled={listBusy}
          onClick={(event) => {
            event.stopPropagation();
            openCampaign(row.id);
          }}
          aria-label={'Abrir campaña ' + row.name}
        >
          <strong>{row.name}</strong>
        </button>
      </td>
      <td>{number(row.component_total)}</td>
      <td>{number(row.bus_total)}</td>
      <td>{row.last_performed_on ? date(row.last_performed_on) : 'Sin registros'}</td>
      <td>
        <ChevronRight size={18} />
      </td>
    </tr>
  );
}

function CampaignListRows({
  items,
  query,
  listBusy,
  openCampaign,
}: { items: CampaignSummary[]; query: string } & ListControls) {
  if (!items.length)
    return <Empty title={query ? 'Sin campañas para esta búsqueda' : 'Sin campañas creadas'} />;
  return (
    <div className="table-scroll">
      <table className="campaign-table">
        <thead>
          <tr>
            <th>Campaña</th>
            <th>Componentes</th>
            <th>Buses con registros</th>
            <th>Último registro</th>
            <th aria-label="Detalle" />
          </tr>
        </thead>
        <tbody>
          {items.map((row) => (
            <CampaignListRow
              key={row.id}
              row={row}
              listBusy={listBusy}
              openCampaign={openCampaign}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}

type ListProps = {
  route: CampaignRoute;
  list: CampaignPageRead<CampaignSummary>;
  update: CampaignUpdate;
} & ListControls;

function CampaignListResults({ route, list, update, listBusy, openCampaign }: ListProps) {
  if (list.error) return <ErrorBox error={list.error} retry={() => void list.refetch()} />;
  const page = list.data;
  if (!page) return <Empty title="Cargando campañas…" />;
  return (
    <>
      <p className="campaign-count" role="status">
        {number(page.total)} {page.total === 1 ? 'campaña' : 'campañas'}
        {listBusy && ' · Actualizando…'}
      </p>
      <CampaignListRows
        items={page.items}
        query={route.query}
        listBusy={listBusy}
        openCampaign={openCampaign}
      />
      <CampaignPages
        offset={route.offset}
        total={page.total}
        busy={listBusy}
        onChange={(value) => update({ campaignOffset: String(value) })}
      />
    </>
  );
}

export function MaintenanceCampaignList(props: ListProps) {
  return (
    <section className="campaign-panel">
      <CampaignSearch
        label="Buscar campaña"
        value={props.route.query}
        placeholder="Nombre u observación…"
        onChange={(query) => props.update({ campaignQuery: query, campaignOffset: '' }, true)}
      />
      <CampaignListResults {...props} />
    </section>
  );
}
