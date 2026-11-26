import { ArrowUpRight, ChevronRight } from 'lucide-react';
import { date, number } from './api';
import { Badge, Empty, ErrorBox } from './ui';
import { PartsLink } from './FleetPartsNavigation';
import type {
  CampaignBus,
  CampaignCoverage,
  CampaignRoute,
  CampaignUpdate,
  useCampaignBuses,
} from './MaintenanceCampaignRead';
import { CampaignPages, CampaignSearch } from './MaintenanceCampaignShared';
import { workConditionLabel } from './MaintenanceWorkState';

type BusActions = {
  update: CampaignUpdate;
  onRegister: (padron: string) => void;
  openWork: (id: string) => void;
  busLink: (padron: string) => string;
};
type Reads = ReturnType<typeof useCampaignBuses>;
type BusesProps = { route: CampaignRoute } & BusActions & Reads;

function CampaignCoverageRow({
  entry,
  openWork,
}: {
  entry: CampaignCoverage;
  openWork: BusActions['openWork'];
}) {
  const { record } = entry;
  return (
    <div className="campaign-coverage">
      <div>
        <strong>{entry.item.component}</strong>
        <small>
          {entry.item.system || 'Sin sistema'} · {workConditionLabel(entry.item.condition)}
        </small>
      </div>
      {record ? (
        <button className="text-button" onClick={() => openWork(record.id)}>
          {date(record.performed_on)} · Abrir trabajo <ArrowUpRight size={14} />
        </button>
      ) : (
        <Badge>Sin registro vigente</Badge>
      )}
    </div>
  );
}

function CampaignBusActions({
  bus,
  update,
  onRegister,
  busLink,
}: { bus: CampaignBus } & Omit<BusActions, 'openWork'>) {
  return (
    <div className="campaign-bus-actions">
      <button className="button secondary" onClick={() => onRegister(bus.padron)}>
        Registrar trabajos
      </button>
      <button
        className="text-button"
        onClick={() =>
          update({
            campaignTab: 'history',
            campaignHistoryPadron: bus.padron,
            campaignHistoryOffset: '',
          })
        }
      >
        Historial de este bus
      </button>
      <PartsLink className="text-button" href={busLink(bus.padron)}>
        Abrir ficha del bus <ArrowUpRight size={14} />
      </PartsLink>
    </div>
  );
}

function CampaignBusCoverage({
  bus,
  busDetail,
  openWork,
  ...actions
}: { bus: CampaignBus; busDetail: Reads['busDetail'] } & BusActions) {
  if (busDetail.error)
    return <ErrorBox error={busDetail.error} retry={() => void busDetail.refetch()} />;
  const data = busDetail.data;
  if (!data) return <Empty title="Cargando trabajos del bus…" />;
  return (
    <>
      {data.coverage.map((entry) => (
        <CampaignCoverageRow
          key={JSON.stringify([entry.item.component, entry.item.system])}
          entry={entry}
          openWork={openWork}
        />
      ))}
      <CampaignBusActions bus={bus} {...actions} />
    </>
  );
}

function CampaignBusRow({
  bus,
  expanded,
  busDetail,
  busesBusy,
  ...actions
}: {
  bus: CampaignBus;
  expanded: boolean;
  busDetail: Reads['busDetail'];
  busesBusy: boolean;
} & BusActions) {
  const { update } = actions;
  return (
    <article className={`campaign-bus${expanded ? ' is-open' : ''}`}>
      <button
        className="campaign-bus-row"
        aria-expanded={expanded}
        disabled={busesBusy}
        onClick={() => update({ campaignBus: expanded ? '' : bus.padron })}
      >
        <strong>Padrón {bus.padron}</strong>
        <span>
          <b>
            {number(bus.components_with_record)} de {number(bus.component_total)}
          </b>
          <small>componentes con registro</small>
        </span>
        <span>
          {bus.components_without_record
            ? `${number(bus.components_without_record)} sin registro`
            : 'Todos con registro'}
        </span>
        <span>{date(bus.last_performed_on)}</span>
        <ChevronRight size={18} />
      </button>
      {expanded && (
        <div className="campaign-bus-content">
          <CampaignBusCoverage bus={bus} busDetail={busDetail} {...actions} />
        </div>
      )}
    </article>
  );
}

function CampaignBusResults({ route, buses, ...actions }: BusesProps) {
  if (buses.error) return <ErrorBox error={buses.error} retry={() => void buses.refetch()} />;
  const page = buses.data;
  if (!page) return <Empty title="Cargando buses…" />;
  return (
    <>
      {!page.items.length && <Empty title="Sin buses con registros para esta consulta" />}
      {page.items.map((bus) => (
        <CampaignBusRow
          key={bus.padron}
          bus={bus}
          expanded={route.expanded === bus.padron}
          {...actions}
        />
      ))}
      <CampaignPages
        offset={route.busOffset}
        total={page.total}
        busy={actions.busesBusy}
        onChange={(value) => actions.update({ campaignBusOffset: String(value), campaignBus: '' })}
      />
    </>
  );
}

export function MaintenanceCampaignBuses(props: BusesProps) {
  return (
    <>
      <CampaignSearch
        label="Buscar padrón"
        value={props.route.busQuery}
        maxLength={100}
        placeholder="Padrón…"
        onChange={(query) =>
          props.update({ campaignBusQuery: query, campaignBusOffset: '', campaignBus: '' }, true)
        }
      />
      <p className="campaign-scope">
        Solo buses con registros. Componentes según la definición actual.
        <span title="Cuenta la presencia de registros vigentes; no verifica cantidades ni asigna otros buses a la campaña.">
          {' '}
          ⓘ
        </span>
      </p>
      <CampaignBusResults {...props} />
    </>
  );
}
