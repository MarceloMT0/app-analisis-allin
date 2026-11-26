import { useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, Layers, Pencil, Plus, RefreshCw } from 'lucide-react';
import { number } from './api';
import { InterventionForm, type Campaign } from './Interventions';
import { navigate } from './navigation';
import { DetailTabs, Empty, ErrorBox } from './ui';
import {
  useCampaignAddress,
  useCampaignBuses,
  useCampaignDefinition,
  useCampaignHistory,
  useCampaignList,
  type CampaignDetail,
  type CampaignRoute,
  type CampaignUpdate,
} from './MaintenanceCampaignRead';
import { MaintenanceCampaignBuses } from './MaintenanceCampaignBuses';
import { MaintenanceCampaignDefinition } from './MaintenanceCampaignDefinition';
import { MaintenanceCampaignHistory } from './MaintenanceCampaignHistory';
import { MaintenanceCampaignList } from './MaintenanceCampaignList';
import './styles/maintenance-campaigns.css';

type CampaignEditor = { edit: boolean; campaign?: Campaign; padron?: string };
type SetEditor = (editor: CampaignEditor | null) => void;

function CampaignHeaderActions({
  selected,
  campaign,
  busy,
  setEditor,
}: {
  selected: boolean;
  campaign?: Campaign;
  busy: boolean;
  setEditor: SetEditor;
}) {
  const client = useQueryClient();
  return (
    <div className="campaign-actions">
      <button
        className="button secondary"
        disabled={busy}
        onClick={() => void client.invalidateQueries({ queryKey: ['interventions'] })}
      >
        <RefreshCw size={17} /> Actualizar datos
      </button>
      {!selected && (
        <button className="button primary" onClick={() => setEditor({ edit: true })}>
          <Plus size={17} /> Nueva campaña
        </button>
      )}
      {selected && campaign && (
        <>
          <button className="button secondary" onClick={() => setEditor({ edit: true, campaign })}>
            <Pencil size={16} /> Editar campaña
          </button>
          <button className="button primary" onClick={() => setEditor({ edit: false, campaign })}>
            <Plus size={17} /> Registrar trabajos
          </button>
        </>
      )}
    </div>
  );
}

function CampaignHeading({
  selected,
  campaign,
  busy,
  setEditor,
}: {
  selected: boolean;
  campaign?: Campaign;
  busy: boolean;
  setEditor: SetEditor;
}) {
  return (
    <header className="page-heading">
      <div className="page-title-group">
        <span className="page-title-icon">
          <Layers size={25} />
        </span>
        <div>
          <h1>{selected ? campaign?.name || 'Campaña' : 'Campañas'}</h1>
          <p>
            {selected
              ? 'Definición, buses con registros e historial de trabajos.'
              : 'Organiza trabajos conjuntos y consulta sus registros por bus.'}
          </p>
        </div>
      </div>
      <CampaignHeaderActions
        selected={selected}
        campaign={campaign}
        busy={busy}
        setEditor={setEditor}
      />
    </header>
  );
}

const tabs = [
  { value: 'definition', label: 'Definición' },
  { value: 'buses', label: 'Buses' },
  { value: 'history', label: 'Historial' },
];
type DetailRead = ReturnType<typeof useCampaignDefinition>;
type DetailControls = {
  route: CampaignRoute;
  update: CampaignUpdate;
  setEditor: SetEditor;
  location: string;
} & ReturnType<typeof useCampaignBuses> &
  ReturnType<typeof useCampaignHistory>;

function campaignBusLink(location: string, padron: string) {
  return `/app/flota/vehiculos/${encodeURIComponent(padron)}?campaignReturn=${encodeURIComponent(location)}`;
}

function openCampaignWork(location: string, id: string) {
  navigate(
    `/app/mantenimiento/trabajos?work=${encodeURIComponent(id)}&campaignReturn=${encodeURIComponent(location)}`,
    false,
  );
}

function CampaignPanel({
  data,
  route,
  update,
  setEditor,
  location,
  ...reads
}: { data: CampaignDetail } & DetailControls) {
  const openWork = (id: string) => openCampaignWork(location, id);
  if (route.tab === 'buses')
    return (
      <MaintenanceCampaignBuses
        {...reads}
        route={route}
        update={update}
        openWork={openWork}
        busLink={(padron) => campaignBusLink(location, padron)}
        onRegister={(padron) => setEditor({ edit: false, campaign: data.campaign, padron })}
      />
    );
  if (route.tab === 'history')
    return (
      <MaintenanceCampaignHistory {...reads} route={route} update={update} openWork={openWork} />
    );
  return (
    <MaintenanceCampaignDefinition
      campaign={data.campaign}
      codeDescriptions={data.code_descriptions}
    />
  );
}

function CampaignSummary({ data }: { data: CampaignDetail }) {
  return (
    <div className="campaign-summary">
      <span>
        <strong>{number(data.campaign.items.length)}</strong> componentes
      </span>
      <span>
        <strong>{number(data.bus_total)}</strong> buses con registros
      </span>
      <span>
        <strong>{number(data.active_records)}</strong> trabajos vigentes
      </span>
    </div>
  );
}

function CampaignDetailView({ detail, ...controls }: { detail: DetailRead } & DetailControls) {
  const { route, update } = controls;
  if (!route.valid)
    return (
      <ErrorBox
        error={
          new Error(
            'El identificador de campaña no es válido. Vuelve a Campañas y selecciona una fila.',
          )
        }
      />
    );
  if (detail.error) return <ErrorBox error={detail.error} retry={() => void detail.refetch()} />;
  const data = detail.data;
  if (!data) return <Empty title="Cargando campaña…" />;
  const { tab } = route;
  return (
    <section className="campaign-panel campaign-detail-panel">
      <CampaignSummary data={data} />
      <DetailTabs
        id="campaign-sections"
        label="Secciones de campaña"
        value={tab}
        onChange={(value) => update({ campaignTab: value })}
        options={tabs}
      />
      <section
        role="tabpanel"
        id={`campaign-sections-${tab}-panel`}
        aria-labelledby={`campaign-sections-${tab}`}
        className="campaign-section"
      >
        <CampaignPanel data={data} {...controls} />
      </section>
    </section>
  );
}

function useCampaignBack(identity: string, listData: unknown, update: CampaignUpdate) {
  const returnFocus = useRef('');
  useEffect(() => {
    if (identity || !listData || !returnFocus.current) return;
    const target = document.getElementById('campaign-' + returnFocus.current);
    if (target) {
      target.focus();
      returnFocus.current = '';
    }
  }, [identity, listData]);
  return () => {
    returnFocus.current = identity;
    update({ campaign: '', campaignTab: '', campaignBus: '', campaignHistoryPadron: '' });
  };
}

export default function MaintenanceCampaigns() {
  const { route, location, update, openCampaign } = useCampaignAddress();
  const { identity } = route;
  const [editor, setEditor] = useState<CampaignEditor | null>(null);
  const { list, listBusy } = useCampaignList(route);
  const detail = useCampaignDefinition(route);
  const buses = useCampaignBuses(route);
  const history = useCampaignHistory(route);
  const back = useCampaignBack(identity, list.data, update);
  return (
    <section className="campaign-workspace" aria-label="Campañas de mantenimiento">
      {identity && (
        <button className="text-button campaign-back" onClick={back}>
          <ArrowLeft size={16} /> Campañas
        </button>
      )}
      <CampaignHeading
        selected={Boolean(identity)}
        campaign={detail.data?.campaign}
        busy={identity ? detail.isFetching : listBusy}
        setEditor={setEditor}
      />
      {identity ? (
        <CampaignDetailView
          detail={detail}
          route={route}
          update={update}
          setEditor={setEditor}
          location={location}
          {...buses}
          {...history}
        />
      ) : (
        <MaintenanceCampaignList
          route={route}
          list={list}
          update={update}
          listBusy={listBusy}
          openCampaign={openCampaign}
        />
      )}
      {editor && (
        <InterventionForm
          campaign={editor.campaign}
          editCampaign={editor.edit}
          initial={{ padron: editor.padron }}
          onClose={() => setEditor(null)}
          onSaved={(saved) => {
            if (saved && saved.id !== identity) openCampaign(saved.id);
          }}
        />
      )}
    </section>
  );
}
