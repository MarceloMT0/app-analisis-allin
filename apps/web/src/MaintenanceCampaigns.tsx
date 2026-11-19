import { kilometers } from './distanceFormat';
import { useEffect, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeft,
  ArrowUpRight,
  ChevronRight,
  Layers,
  Pencil,
  Plus,
  RefreshCw,
  Search,
} from 'lucide-react';
import { appApi, date, number } from './api';
import { InterventionForm, type Campaign, type RecordRow } from './Interventions';
import { navigate, useLocation } from './navigation';
import { Badge, DetailTabs, Empty, ErrorBox } from './ui';
import { PartsLink } from './FleetPartsNavigation';
import { searchHint } from './textSearch';
import './styles/maintenance-campaigns.css';

const root = '/ficha/intervenciones';
const uuid = /^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}$/i;
const offsetOf = (value: string | null) => {
  const offset = Number(value);
  return Number.isSafeInteger(offset) && offset >= 0 ? offset : 0;
};
type Page<T> = { items: T[]; total: number };
type Summary = {
  id: string;
  name: string;
  component_total: number;
  bus_total: number;
  active_records: number;
  last_performed_on: string | null;
};
type Detail = {
  campaign: Campaign;
  bus_total: number;
  active_records: number;
  code_descriptions: Record<string, string>;
};
type Bus = {
  padron: string;
  component_total: number;
  components_with_record: number;
  components_without_record: number;
  active_records: number;
  last_performed_on: string | null;
};
type BusDetail = Bus & {
  coverage: { item: Campaign['items'][number]; record: RecordRow | null }[];
};

function Pages({
  offset,
  total,
  busy,
  onChange,
}: {
  offset: number;
  total: number;
  busy: boolean;
  onChange: (value: number) => void;
}) {
  return (
    <nav className="campaign-pages" aria-label="Páginas de campañas">
      <span>
        {total
          ? `${offset + 1}–${Math.min(offset + 25, total)} de ${number(total)}`
          : '0 resultados'}
      </span>
      <div>
        <button
          className="button secondary"
          disabled={!offset || busy}
          onClick={() => onChange(Math.max(0, offset - 25))}
        >
          Anterior
        </button>
        <button
          className="button secondary"
          disabled={offset + 25 >= total || busy}
          onClick={() => onChange(offset + 25)}
        >
          Siguiente
        </button>
      </div>
    </nav>
  );
}

export default function MaintenanceCampaigns() {
  const location = useLocation(),
    params = new URL(location, window.location.origin).searchParams;
  const identity = params.get('campaign') || '',
    query = params.get('campaignQuery') || '';
  const tab = ['buses', 'history'].includes(params.get('campaignTab') || '')
    ? params.get('campaignTab')!
    : 'definition';
  const offset = offsetOf(params.get('campaignOffset')),
    busOffset = offsetOf(params.get('campaignBusOffset')),
    historyOffset = offsetOf(params.get('campaignHistoryOffset'));
  const busQuery = params.get('campaignBusQuery') || '',
    historyQuery = params.get('campaignHistoryQuery') || '';
  const historyStatus = ['active', 'voided'].includes(params.get('campaignHistoryStatus') || '')
    ? params.get('campaignHistoryStatus')!
    : 'all';
  const historyPadron = params.get('campaignHistoryPadron') || '',
    expanded = params.get('campaignBus') || '';
  const [search, setSearch] = useState(query),
    [busSearch, setBusSearch] = useState(busQuery),
    [historySearch, setHistorySearch] = useState(historyQuery);
  const [editor, setEditor] = useState<{
    edit: boolean;
    campaign?: Campaign;
    padron?: string;
  } | null>(null);
  const client = useQueryClient();
  const returnFocus = useRef('');
  useEffect(() => {
    const timer = setTimeout(() => setSearch(query), 250);
    return () => clearTimeout(timer);
  }, [query]);
  useEffect(() => {
    const timer = setTimeout(() => setBusSearch(busQuery), 250);
    return () => clearTimeout(timer);
  }, [busQuery]);
  useEffect(() => {
    const timer = setTimeout(() => setHistorySearch(historyQuery), 250);
    return () => clearTimeout(timer);
  }, [historyQuery]);
  function update(values: Record<string, string>, replace = false) {
    const next = new URLSearchParams(window.location.search);
    Object.entries(values).forEach(([key, value]) =>
      value ? next.set(key, value) : next.delete(key),
    );
    navigate('/app/mantenimiento/campanas' + (next.size ? '?' + next : ''), false, replace);
  }
  function openCampaign(id: string) {
    update({
      campaign: id,
      campaignTab: '',
      campaignBus: '',
      campaignHistoryPadron: '',
      campaignBusOffset: '',
      campaignHistoryOffset: '',
    });
  }
  const list = useQuery({
    queryKey: ['interventions', 'campaign-list', search, offset],
    enabled: !identity,
    queryFn: ({ signal }) =>
      appApi<Page<Summary>>(
        root +
          '/campanas/lista?' +
          new URLSearchParams({ query: search, offset: String(offset), limit: '25' }),
        { signal },
      ),
  });
  const detail = useQuery({
    queryKey: ['interventions', 'campaign-detail', identity],
    enabled: uuid.test(identity),
    queryFn: ({ signal }) => appApi<Detail>(root + '/campanas/' + identity, { signal }),
  });
  const buses = useQuery({
    queryKey: ['interventions', 'campaign-buses', identity, busSearch, busOffset],
    enabled: uuid.test(identity) && tab === 'buses',
    queryFn: ({ signal }) =>
      appApi<Page<Bus>>(
        root +
          '/campanas/' +
          identity +
          '/buses?' +
          new URLSearchParams({ query: busSearch, offset: String(busOffset), limit: '25' }),
        { signal },
      ),
  });
  const busDetail = useQuery({
    queryKey: ['interventions', 'campaign-bus', identity, expanded],
    enabled: uuid.test(identity) && tab === 'buses' && Boolean(expanded),
    queryFn: ({ signal }) =>
      appApi<BusDetail>(root + '/campanas/' + identity + '/buses/' + encodeURIComponent(expanded), {
        signal,
      }),
  });
  const history = useQuery({
    queryKey: [
      'interventions',
      'campaign-history',
      identity,
      historySearch,
      historyStatus,
      historyPadron,
      historyOffset,
    ],
    enabled: uuid.test(identity) && tab === 'history',
    queryFn: ({ signal }) =>
      appApi<Page<RecordRow>>(
        root +
          '?' +
          new URLSearchParams({
            campaign_id: identity,
            query: historySearch,
            padron: historyPadron,
            status: historyStatus,
            offset: String(historyOffset),
            limit: '25',
          }),
        { signal },
      ),
  });
  const campaign = detail.data?.campaign;
  useEffect(() => {
    if (identity || !list.data || !returnFocus.current) return;
    const target = document.getElementById('campaign-' + returnFocus.current);
    if (target) {
      target.focus();
      returnFocus.current = '';
    }
  }, [identity, list.data]);
  const listBusy = list.isFetching || query !== search,
    busesBusy = buses.isFetching || busQuery !== busSearch,
    historyBusy = history.isFetching || historyQuery !== historySearch;
  const openWork = (id: string) =>
    navigate(
      `/app/mantenimiento/trabajos?work=${encodeURIComponent(id)}&campaignReturn=${encodeURIComponent(location)}`,
      false,
    );
  const busLink = (padron: string) =>
    `/app/flota/vehiculos/${encodeURIComponent(padron)}?campaignReturn=${encodeURIComponent(location)}`;
  const back = () => {
    returnFocus.current = identity;
    update({ campaign: '', campaignTab: '', campaignBus: '', campaignHistoryPadron: '' });
  };
  return (
    <section className="campaign-workspace" aria-label="Campañas de mantenimiento">
      {identity && (
        <button className="text-button campaign-back" onClick={back}>
          <ArrowLeft size={16} />
          Campañas
        </button>
      )}
      <header className="page-heading">
        <div className="page-title-group">
          <span className="page-title-icon">
            <Layers size={25} />
          </span>
          <div>
            <h1>{identity ? campaign?.name || 'Campaña' : 'Campañas'}</h1>
            <p>
              {identity
                ? 'Definición, buses con registros e historial de trabajos.'
                : 'Organiza trabajos conjuntos y consulta sus registros por bus.'}
            </p>
          </div>
        </div>
        <div className="campaign-actions">
          <button
            className="button secondary"
            disabled={identity ? detail.isFetching : list.isFetching}
            onClick={() => void client.invalidateQueries({ queryKey: ['interventions'] })}
          >
            <RefreshCw size={17} />
            Actualizar datos
          </button>
          {!identity ? (
            <button className="button primary" onClick={() => setEditor({ edit: true })}>
              <Plus size={17} />
              Nueva campaña
            </button>
          ) : (
            campaign && (
              <>
                <button
                  className="button secondary"
                  onClick={() => setEditor({ edit: true, campaign })}
                >
                  <Pencil size={16} />
                  Editar campaña
                </button>
                <button
                  className="button primary"
                  onClick={() => setEditor({ edit: false, campaign })}
                >
                  <Plus size={17} />
                  Registrar trabajos
                </button>
              </>
            )
          )}
        </div>
      </header>
      {!identity ? (
        <section className="campaign-panel">
          <label className="campaign-search">
            Buscar campaña
            <span>
              <Search size={17} />
              <input
                value={query}
                maxLength={200}
                placeholder="Nombre u observación…"
                title={searchHint}
                onChange={(event) =>
                  update({ campaignQuery: event.target.value, campaignOffset: '' }, true)
                }
              />
            </span>
          </label>
          {list.error ? (
            <ErrorBox error={list.error} retry={() => void list.refetch()} />
          ) : !list.data ? (
            <Empty title="Cargando campañas…" />
          ) : (
            <>
              <p className="campaign-count" role="status">
                {number(list.data.total)} {list.data.total === 1 ? 'campaña' : 'campañas'}
                {listBusy && ' · Actualizando…'}
              </p>
              {!list.data.items.length ? (
                <Empty title={query ? 'Sin campañas para esta búsqueda' : 'Sin campañas creadas'} />
              ) : (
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
                      {list.data.items.map((row) => (
                        <tr
                          key={row.id}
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
                          <td>
                            {row.last_performed_on ? date(row.last_performed_on) : 'Sin registros'}
                          </td>
                          <td>
                            <ChevronRight size={18} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <Pages
                offset={offset}
                total={list.data.total}
                busy={listBusy}
                onChange={(value) => update({ campaignOffset: String(value) })}
              />
            </>
          )}
        </section>
      ) : !uuid.test(identity) ? (
        <ErrorBox
          error={
            new Error(
              'El identificador de campaña no es válido. Vuelve a Campañas y selecciona una fila.',
            )
          }
        />
      ) : detail.error ? (
        <ErrorBox error={detail.error} retry={() => void detail.refetch()} />
      ) : !campaign ? (
        <Empty title="Cargando campaña…" />
      ) : (
        <section className="campaign-panel campaign-detail-panel">
          <div className="campaign-summary">
            <span>
              <strong>{number(campaign.items.length)}</strong> componentes
            </span>
            <span>
              <strong>{number(detail.data?.bus_total)}</strong> buses con registros
            </span>
            <span>
              <strong>{number(detail.data?.active_records)}</strong> trabajos vigentes
            </span>
          </div>
          <DetailTabs
            id="campaign-sections"
            label="Secciones de campaña"
            value={tab}
            onChange={(value) => update({ campaignTab: value })}
            options={[
              { value: 'definition', label: 'Definición' },
              { value: 'buses', label: 'Buses' },
              { value: 'history', label: 'Historial' },
            ]}
          />
          <section
            role="tabpanel"
            id={`campaign-sections-${tab}-panel`}
            aria-labelledby={`campaign-sections-${tab}`}
            className="campaign-section"
          >
            {tab === 'definition' ? (
              <>
                {campaign.notes && <p className="campaign-notes">{campaign.notes}</p>}
                <div className="table-scroll">
                  <table className="campaign-table">
                    <thead>
                      <tr>
                        <th>Componente controlado</th>
                        <th>Trabajo</th>
                        <th>Cantidad por bus</th>
                        <th>Vida asignada</th>
                      </tr>
                    </thead>
                    <tbody>
                      {campaign.items.map((item) => (
                        <tr key={JSON.stringify([item.component, item.system])}>
                          <td>
                            <strong>{item.component}</strong>
                            <small>{item.system || 'Sin sistema'}</small>
                            {item.code && (
                              <small>
                                {detail.data?.code_descriptions[item.code] ||
                                  'Descripción no disponible'}
                                <br />
                                {item.code}
                              </small>
                            )}
                            {item.notes && <small>{item.notes}</small>}
                          </td>
                          <td>{item.condition === 'new' ? 'Reemplazo nuevo' : 'Reparación'}</td>
                          <td>{number(item.quantity ?? 1)}</td>
                          <td>
                            {item.life_km == null
                              ? 'Automática por padrón'
                              : kilometers(item.life_km) + ' km'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            ) : tab === 'buses' ? (
              <>
                <label className="campaign-search">
                  Buscar padrón
                  <span>
                    <Search size={17} />
                    <input
                      value={busQuery}
                      maxLength={100}
                      placeholder="Padrón…"
                      title={searchHint}
                      onChange={(event) =>
                        update(
                          {
                            campaignBusQuery: event.target.value,
                            campaignBusOffset: '',
                            campaignBus: '',
                          },
                          true,
                        )
                      }
                    />
                  </span>
                </label>
                <p className="campaign-scope">
                  Solo buses con registros. Componentes según la definición actual.
                  <span title="Cuenta la presencia de registros vigentes; no verifica cantidades ni asigna otros buses a la campaña.">
                    {' '}
                    ⓘ
                  </span>
                </p>
                {buses.error ? (
                  <ErrorBox error={buses.error} retry={() => void buses.refetch()} />
                ) : !buses.data ? (
                  <Empty title="Cargando buses…" />
                ) : (
                  <>
                    {!buses.data.items.length && (
                      <Empty title="Sin buses con registros para esta consulta" />
                    )}
                    {buses.data.items.map((bus) => (
                      <article
                        className={`campaign-bus${expanded === bus.padron ? ' is-open' : ''}`}
                        key={bus.padron}
                      >
                        <button
                          className="campaign-bus-row"
                          aria-expanded={expanded === bus.padron}
                          disabled={busesBusy}
                          onClick={() =>
                            update({ campaignBus: expanded === bus.padron ? '' : bus.padron })
                          }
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
                        {expanded === bus.padron && (
                          <div className="campaign-bus-content">
                            {busDetail.error ? (
                              <ErrorBox
                                error={busDetail.error}
                                retry={() => void busDetail.refetch()}
                              />
                            ) : !busDetail.data ? (
                              <Empty title="Cargando trabajos del bus…" />
                            ) : (
                              <>
                                {busDetail.data.coverage.map((entry) => (
                                  <div
                                    className="campaign-coverage"
                                    key={JSON.stringify([entry.item.component, entry.item.system])}
                                  >
                                    <div>
                                      <strong>{entry.item.component}</strong>
                                      <small>
                                        {entry.item.system || 'Sin sistema'} ·{' '}
                                        {entry.item.condition === 'new'
                                          ? 'Reemplazo nuevo'
                                          : 'Reparación'}
                                      </small>
                                    </div>
                                    {entry.record ? (
                                      <button
                                        className="text-button"
                                        onClick={() => openWork(entry.record!.id)}
                                      >
                                        {date(entry.record.performed_on)} · Abrir trabajo{' '}
                                        <ArrowUpRight size={14} />
                                      </button>
                                    ) : (
                                      <Badge>Sin registro vigente</Badge>
                                    )}
                                  </div>
                                ))}
                                <div className="campaign-bus-actions">
                                  <button
                                    className="button secondary"
                                    onClick={() =>
                                      setEditor({ edit: false, campaign, padron: bus.padron })
                                    }
                                  >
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
                              </>
                            )}
                          </div>
                        )}
                      </article>
                    ))}
                    <Pages
                      offset={busOffset}
                      total={buses.data.total}
                      busy={busesBusy}
                      onChange={(value) =>
                        update({ campaignBusOffset: String(value), campaignBus: '' })
                      }
                    />
                  </>
                )}
              </>
            ) : (
              <>
                <div className="campaign-history-filters">
                  <label className="campaign-search">
                    Buscar en el historial
                    <span>
                      <Search size={17} />
                      <input
                        value={historyQuery}
                        maxLength={200}
                        placeholder="Padrón, componente u observación…"
                        title={searchHint}
                        onChange={(event) =>
                          update(
                            { campaignHistoryQuery: event.target.value, campaignHistoryOffset: '' },
                            true,
                          )
                        }
                      />
                    </span>
                  </label>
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
                      onClick={() =>
                        update({ campaignHistoryPadron: '', campaignHistoryOffset: '' })
                      }
                    >
                      Padrón {historyPadron} ×
                    </button>
                  )}
                </div>
                {history.error ? (
                  <ErrorBox error={history.error} retry={() => void history.refetch()} />
                ) : !history.data ? (
                  <Empty title="Cargando historial…" />
                ) : (
                  <>
                    {!history.data.items.length ? (
                      <Empty title="Sin trabajos para esta consulta" />
                    ) : (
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
                            {history.data.items.map((row) => (
                              <tr
                                key={row.id}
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
                                <td>
                                  {row.condition === 'new' ? 'Reemplazo nuevo' : 'Reparación'}
                                </td>
                                <td>
                                  <Badge>{row.is_active ? 'Registrado' : 'Anulado'}</Badge>
                                </td>
                                <td>
                                  <ChevronRight size={17} />
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                    <Pages
                      offset={historyOffset}
                      total={history.data.total}
                      busy={historyBusy}
                      onChange={(value) => update({ campaignHistoryOffset: String(value) })}
                    />
                  </>
                )}
              </>
            )}
          </section>
        </section>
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
