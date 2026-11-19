import { kilometers } from './distanceFormat';
import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowUpRight, ChevronRight, Plus, RefreshCw, Search, Wrench } from 'lucide-react';
import { appApi, date, number } from './api';
import { InterventionAnnul, InterventionForm, type RecordRow } from './Interventions';
import { navigate, useLocation } from './navigation';
import { Badge, Empty, ErrorBox, Modal } from './ui';
import { FilterToolbar } from './FilterToolbar';
import { HistoricalPicker } from './HistoricalPicker';
import { PartsLink } from './FleetPartsNavigation';
import { searchHint } from './textSearch';
import { usePublicationState } from './publicationState';
import './styles/fleet-historical.css';
import './styles/maintenance-work.css';

const root = '/ficha/intervenciones';
const pageSize = 25;
const uuid = /^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}$/i;
type Scope = { component: string; system: string };
type History = { items: RecordRow[]; total: number; has_more: boolean; components: Scope[] };
const validDate = (value: string | null) => (/^\d{4}-\d{2}-\d{2}$/.test(value || '') ? value! : '');

export default function MaintenanceWork() {
  const location = useLocation();
  const params = new URL(location, window.location.origin).searchParams;
  const query = params.get('workQuery') || '';
  const condition = ['new', 'repair'].includes(params.get('workType') || '')
    ? params.get('workType')!
    : '';
  const status = ['active', 'voided'].includes(params.get('workStatus') || '')
    ? params.get('workStatus')!
    : 'all';
  const from = validDate(params.get('workFrom')),
    to = validDate(params.get('workTo'));
  const padron = params.get('padron') || '';
  const scope = {
    component: params.get('workComponent') || '',
    system: params.get('workSystem') || '',
  };
  const rawOffset = Number(params.get('workOffset'));
  const offset = Number.isSafeInteger(rawOffset) && rawOffset >= 0 ? rawOffset : 0;
  const selected = params.get('work') || '';
  const [search, setSearch] = useState(query);
  const [register, setRegister] = useState(false);
  const [cancel, setCancel] = useState<RecordRow | null>(null);
  const client = useQueryClient();
  const publication = usePublicationState();
  useEffect(() => {
    const timer = setTimeout(() => setSearch(query), 250);
    return () => clearTimeout(timer);
  }, [query]);
  function update(values: Record<string, string>, reset = false, replace = false) {
    const next = new URLSearchParams(window.location.search);
    if (reset) {
      next.delete('workOffset');
      next.delete('work');
    }
    Object.entries(values).forEach(([key, value]) =>
      value ? next.set(key, value) : next.delete(key),
    );
    navigate(window.location.pathname + (next.size ? '?' + next : ''), false, replace);
  }
  const history = useQuery({
    queryKey: [
      'interventions',
      'work-list',
      search,
      padron,
      scope.component,
      scope.system,
      condition,
      status,
      from,
      to,
      offset,
    ],
    queryFn: ({ signal }) => {
      const request = new URLSearchParams({
        query: search,
        padron,
        status,
        offset: String(offset),
        limit: String(pageSize),
      });
      if (scope.component) {
        request.set('component', scope.component);
        request.set('system', scope.system);
      }
      if (condition) request.set('condition', condition);
      if (from) request.set('date_from', from);
      if (to) request.set('date_to', to);
      return appApi<History>(root + '?' + request, { signal });
    },
  });
  const detail = useQuery({
    queryKey: ['interventions', 'work-detail', selected],
    queryFn: ({ signal }) => appApi<RecordRow>(root + '/registros/' + selected, { signal }),
    enabled: uuid.test(selected),
  });
  const waiting = query !== search || history.isFetching;
  const row = detail.data;
  const close = () => update({ work: '' });
  return (
    <section className="maintenance-work" aria-label="Trabajos de mantenimiento">
      <header className="page-heading">
        <div className="page-title-group">
          <span className="page-title-icon">
            <Wrench size={25} />
          </span>
          <div>
            <h1>Trabajos</h1>
            <p>Consulta y registra reparaciones y reemplazos de la flota.</p>
          </div>
        </div>
        <div className="work-actions">
          <button
            className="button secondary"
            disabled={history.isFetching}
            onClick={() => void client.invalidateQueries({ queryKey: ['interventions'] })}
          >
            <RefreshCw size={17} />
            Actualizar datos
          </button>
          <button className="button primary" onClick={() => setRegister(true)}>
            <Plus size={18} />
            Registrar trabajo
          </button>
        </div>
      </header>
      {publication.data?.active && (
        <p className="notice" role="status">
          Actualizando vencimientos…
        </p>
      )}
      <section className="work-panel">
        <FilterToolbar
          className="work-filters"
          additionalSelections={
            padron
              ? [
                  {
                    key: 'padron',
                    label: 'Padrón',
                    value: padron,
                    remove: () => update({ padron: '' }, true),
                  },
                ]
              : []
          }
        >
          <label className="work-search">
            Buscar
            <span>
              <Search size={18} />
              <input
                value={query}
                maxLength={200}
                placeholder="Padrón, componente u observación…"
                title={searchHint}
                onChange={(event) => update({ workQuery: event.target.value }, true, true)}
              />
            </span>
          </label>
          <HistoricalPicker
            value={scope}
            options={[{ component: '', system: '' }, ...(history.data?.components || [])]}
            disabled={!history.data}
            emptyLabel="Todos los componentes"
            searchLabel="Buscar componente del trabajo"
            onChange={(item) =>
              update({ workComponent: item.component, workSystem: item.system }, true)
            }
          />
          <label>
            Trabajo
            <select
              value={condition}
              onChange={(event) => update({ workType: event.target.value }, true)}
            >
              <option value="">Todos</option>
              <option value="repair">Reparación</option>
              <option value="new">Reemplazo nuevo</option>
            </select>
          </label>
          <label>
            Estado
            <select
              value={status}
              onChange={(event) =>
                update({ workStatus: event.target.value === 'all' ? '' : event.target.value }, true)
              }
            >
              <option value="all">Todos</option>
              <option value="active">Registrados</option>
              <option value="voided">Anulados</option>
            </select>
          </label>
          <label>
            Desde
            <input
              type="date"
              value={from}
              onChange={(event) => update({ workFrom: event.target.value }, true)}
            />
          </label>
          <label>
            Hasta
            <input
              type="date"
              value={to}
              min={from || undefined}
              onChange={(event) => update({ workTo: event.target.value }, true)}
            />
          </label>
          <button
            className="text-button"
            onClick={() =>
              update(
                Object.fromEntries(
                  [
                    'workQuery',
                    'padron',
                    'workComponent',
                    'workSystem',
                    'workType',
                    'workStatus',
                    'workFrom',
                    'workTo',
                  ].map((key) => [key, '']),
                ),
                true,
              )
            }
          >
            Limpiar
          </button>
        </FilterToolbar>
        {history.error ? (
          <ErrorBox error={history.error} retry={() => void history.refetch()} />
        ) : history.isPending ? (
          <Empty title="Cargando trabajos…" />
        ) : (
          <>
            <div className="work-count" role="status">
              {number(history.data.total)} {history.data.total === 1 ? 'trabajo' : 'trabajos'}
              {waiting && <span className="muted"> · Actualizando…</span>}
            </div>
            {history.data.items.length === 0 ? (
              <Empty title="No hay trabajos para esta consulta" />
            ) : (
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
                    {history.data.items.map((item) => (
                      <tr
                        key={item.id}
                        onClick={() => {
                          if (!waiting) update({ work: item.id });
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
                              update({ work: item.id });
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
                        <td>{item.condition === 'new' ? 'Reemplazo nuevo' : 'Reparación'}</td>
                        <td>
                          <Badge>{item.is_active ? 'Registrado' : 'Anulado'}</Badge>
                        </td>
                        <td>
                          <ChevronRight size={18} aria-hidden="true" />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <nav className="work-pages" aria-label="Páginas de trabajos">
              <span className="muted">
                {history.data.total
                  ? `${offset + 1}–${Math.min(offset + pageSize, history.data.total)} de ${number(history.data.total)}`
                  : '0 trabajos'}
              </span>
              <div>
                <button
                  className="button secondary"
                  disabled={!offset || waiting}
                  onClick={() => update({ workOffset: String(Math.max(0, offset - pageSize)) })}
                >
                  Anterior
                </button>
                <button
                  className="button secondary"
                  disabled={!history.data.has_more || waiting}
                  onClick={() => update({ workOffset: String(offset + pageSize) })}
                >
                  Siguiente
                </button>
              </div>
            </nav>
          </>
        )}
      </section>
      {selected && (
        <Modal
          open
          title={row?.component || 'Detalle del trabajo'}
          description={row ? `Padrón ${row.padron}${row.system ? ' · ' + row.system : ''}` : ''}
          onClose={close}
          closeOnOutside
          wide
          className="work-detail"
          returnFocusId={'work-' + selected}
        >
          {!uuid.test(selected) ? (
            <ErrorBox
              error={
                new Error(
                  'El identificador del trabajo no es válido. Cierra el detalle y selecciona una fila.',
                )
              }
            />
          ) : detail.error ? (
            <ErrorBox error={detail.error} retry={() => void detail.refetch()} />
          ) : !row ? (
            <Empty title="Cargando trabajo…" />
          ) : (
            <div className="work-detail-body">
              <div className="work-detail-summary">
                <Badge>{row.is_active ? 'Registrado' : 'Anulado'}</Badge>
                <span>{row.condition === 'new' ? 'Reemplazo nuevo' : 'Reparación'}</span>
              </div>
              <div className="work-detail-date">
                <span>Fecha del trabajo</span>
                <strong>{date(row.performed_on)}</strong>
              </div>
              <dl className="work-detail-grid">
                <div>
                  <dt>Kilometraje al intervenir</dt>
                  <dd>{kilometers(row.odometer_km)} km</dd>
                </div>
                <div>
                  <dt>Vida asignada</dt>
                  <dd>{kilometers(row.life_km)} km</dd>
                </div>
                <div>
                  <dt>Cantidad</dt>
                  <dd>{number(row.quantity ?? 1)}</dd>
                </div>
                {row.code && (
                  <div>
                    <dt>Código registrado</dt>
                    <dd>{row.code}</dd>
                  </div>
                )}
                {row.campaign_name && (
                  <div>
                    <dt>Campaña</dt>
                    <dd>
                      {row.campaign_id ? (
                        <PartsLink
                          className="text-button"
                          href={`/app/mantenimiento/campanas?campaign=${encodeURIComponent(row.campaign_id)}&workReturn=${encodeURIComponent(location)}`}
                        >
                          {row.campaign_name} <ArrowUpRight size={14} />
                        </PartsLink>
                      ) : (
                        row.campaign_name
                      )}
                    </dd>
                  </div>
                )}
              </dl>
              {row.notes && (
                <section className="work-notes">
                  <h3>Observaciones</h3>
                  <p>{row.notes}</p>
                </section>
              )}
              <footer className="work-detail-footer">
                <PartsLink
                  className="text-button"
                  href={`/app/flota/vehiculos/${encodeURIComponent(row.padron)}?workReturn=${encodeURIComponent(location)}`}
                >
                  Abrir ficha del bus <ArrowUpRight size={16} />
                </PartsLink>
                {row.is_active && (
                  <button className="text-button work-annul" onClick={() => setCancel(row)}>
                    Anular trabajo
                  </button>
                )}
              </footer>
            </div>
          )}
        </Modal>
      )}
      {register && (
        <InterventionForm
          workPresentation
          initial={{ padron }}
          onClose={() => setRegister(false)}
        />
      )}
      {cancel && <InterventionAnnul record={cancel} onClose={() => setCancel(null)} />}
    </section>
  );
}
