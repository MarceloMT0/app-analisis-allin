import { kilometers } from './distanceFormat';
import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowUpRight, ChevronRight, ListFilter, RefreshCw, Repeat2, Search } from 'lucide-react';
import {
  appApi,
  date,
  number,
  type RepeatedOutputCase,
  type RepeatedOutputPanel,
  type RepeatedOutputDetail,
} from './api';
import { navigate, useLocation, useViewActive } from './navigation';
import { SiteFilter, SiteLabels } from './SiteFilter';
import { MultiSelectFilter } from './MultiSelectFilter';
import { PartsLink } from './FleetPartsNavigation';
import { AnalysisScopeFilter } from './AnalysisScopeFilter';
import { Empty, ErrorBox, Modal } from './ui';
import { searchHint } from './textSearch';
import { usePublicationState } from './publicationState';
import './styles/repeated-outputs.css';

const root = '/app/datos/salidas/repeticiones';
const uuid = /^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}$/i;
const offsetOf = (value: string | null) =>
  Number.isSafeInteger(Number(value)) && Number(value) >= 0 ? Number(value) : 0;
const types: Record<string, string> = {
  REPEATED: 'Salida repetida',
  CLOSE_OUTPUT: 'Salida cercana',
  QUOTA_EXCEEDED: 'Cupo excedido',
  LIQUID_OVERUSE: 'Líquido sobre lo habitual',
  REVIEW: 'Revisar datos',
  MULTIPLE_CODES: 'Múltiples códigos',
  CONDITION_UNRESOLVED: 'Condición no resuelta',
};
const severities: Record<string, string> = {
  critical: 'Crítico',
  high: 'Alto',
  medium: 'Medio',
  review: 'Revisar',
};
const quantity = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 6 });
const amount = (value: number | null, unit: string) =>
  value == null ? 'Sin cantidad comparable' : `${quantity.format(value)} ${unit || 'Sin unidad'}`;
const knownType = (item: RepeatedOutputCase) => types[item.case_type] || item.case_type;
function Priority({ value }: { value: string }) {
  const key = value.toLowerCase();
  return (
    <span className={`repetitions-priority ${severities[key] ? key : 'unknown'}`}>
      {severities[key] || value || 'Sin prioridad'}
    </span>
  );
}

function CaseResult({ item }: { item: RepeatedOutputCase }) {
  if (['REPEATED', 'CLOSE_OUTPUT'].includes(item.case_type))
    return (
      <strong>
        {item.km_between != null
          ? `${kilometers(item.km_between)} km`
          : item.days_between != null
            ? `${number(item.days_between)} días`
            : 'Sin intervalo calculable'}
      </strong>
    );
  return (
    <>
      <strong>{amount(item.quantity_total, item.unit)}</strong>
      {item.effective_limit != null && (
        <small>Límite: {amount(item.effective_limit, item.unit)}</small>
      )}
    </>
  );
}

function CaseDetail({
  id,
  calculation,
  eventsOffset,
  returnTo,
  close,
  paginate,
}: {
  id: number;
  calculation: string;
  eventsOffset: number;
  returnTo: string;
  close: () => void;
  paginate: (offset: number) => void;
}) {
  const query = useQuery({
    queryKey: ['repetition-case', calculation, id],
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    queryFn: ({ signal }) =>
      appApi<RepeatedOutputDetail>(
        `/analisis/salidas-repetidas/${id}?` + new URLSearchParams({ calculation_id: calculation }),
        { signal },
      ),
  });
  const item = query.data?.item;
  const pair = item && ['REPEATED', 'CLOSE_OUTPUT'].includes(item.case_type);
  const catalog = new URLSearchParams({
    entity_component: item?.component || '',
    entity_system: item?.system || '',
    repeatedReturn: returnTo,
  });
  const bus = new URLSearchParams({ vehicleCalculation: calculation, repeatedReturn: returnTo });
  const events = item?.events || [];
  return (
    <Modal
      open
      title={item?.component || 'Detalle de repetición'}
      description={
        item
          ? [`Padrón ${item.padron}`, item.system].filter(Boolean).join(' · ')
          : 'Salidas comparadas'
      }
      onClose={close}
      closeOnOutside
      returnFocusId={'repetition-' + id}
      className="repetitions-dialog"
    >
      <div className="repetitions-detail">
        {query.error ? (
          <ErrorBox error={query.error} retry={() => void query.refetch()} />
        ) : !item ? (
          <Empty title="Consultando caso…" />
        ) : (
          <>
            <div className="repetitions-reason">
              <Priority value={item.severity} />
              <strong>{knownType(item)}</strong>
              <SiteLabels sites={item.sites} />
            </div>
            <div className="repetitions-hero">
              <span>
                {pair
                  ? item.km_between != null
                    ? 'Recorrido entre salidas'
                    : 'Tiempo entre salidas'
                  : item.window_km != null
                    ? 'Cantidad en la ventana'
                    : 'Cantidad registrada'}
              </span>
              <strong>
                {pair ? (
                  item.km_between != null ? (
                    <>
                      {kilometers(item.km_between)} <small>km</small>
                    </>
                  ) : item.days_between != null ? (
                    <>
                      {number(item.days_between)} <small>días</small>
                    </>
                  ) : (
                    <span className="repetitions-missing">Intervalo no calculable</span>
                  )
                ) : item.quantity_total != null ? (
                  <>
                    {quantity.format(item.quantity_total)}{' '}
                    <small>{item.unit || 'Sin unidad'}</small>
                  </>
                ) : (
                  <span className="repetitions-missing">Cantidad no comparable</span>
                )}
              </strong>
            </div>
            <dl className="repetitions-metrics">
              {pair && item.km_between != null && item.days_between != null && (
                <div>
                  <dt>Tiempo entre salidas</dt>
                  <dd>{number(item.days_between)} días</dd>
                </div>
              )}
              {pair && item.frequency_km != null && (
                <div>
                  <dt>Frecuencia de referencia</dt>
                  <dd>{kilometers(item.frequency_km)} km</dd>
                </div>
              )}
              {pair && item.life_percent != null && (
                <div>
                  <dt>Recorrido / referencia</dt>
                  <dd>{number(item.life_percent)} %</dd>
                </div>
              )}
              {!pair && item.effective_limit != null && (
                <div>
                  <dt>Límite aplicado</dt>
                  <dd>{amount(item.effective_limit, item.unit)}</dd>
                </div>
              )}
              {!pair && item.excess_quantity != null && (
                <div>
                  <dt>Exceso</dt>
                  <dd>{amount(item.excess_quantity, item.unit)}</dd>
                </div>
              )}
              {!pair && item.usage_percent != null && (
                <div>
                  <dt>Uso del límite</dt>
                  <dd>{number(item.usage_percent)} %</dd>
                </div>
              )}
            </dl>
            {!!item.issues.length && (
              <div className="repetitions-issues" role="note">
                <strong>Datos por revisar</strong>
                <ul>
                  {item.issues.map((issue, i) => (
                    <li key={i}>{issue}</li>
                  ))}
                </ul>
              </div>
            )}
            <section className="repetitions-evidence" aria-label="Salidas del caso">
              <header>
                <h3>Salidas comparadas</h3>
                <span>
                  {number(item.event_count)} eventos ·{' '}
                  {item.window_km != null
                    ? `Al ${date(item.end_date)}`
                    : `${date(item.start_date)} — ${date(item.end_date)}`}
                </span>
              </header>
              {!events.length ? (
                <Empty title="Sin evidencia de salidas disponible" />
              ) : (
                <ol start={eventsOffset + 1}>
                  {events.slice(eventsOffset, eventsOffset + 10).map((event, index) => (
                    <li key={`${event.date}:${event.work_order}:${index}`}>
                      <div className="repetitions-event-top">
                        <strong>{date(event.date)}</strong>
                        <span>{event.work_order ? `OT ${event.work_order}` : 'Sin OT'}</span>
                        <strong>{amount(event.quantity, event.unit)}</strong>
                      </div>
                      <div className="repetitions-event-products">
                        {event.descriptions.length ? (
                          event.descriptions.map((value, i) => <strong key={i}>{value}</strong>)
                        ) : (
                          <strong>Descripción no disponible</strong>
                        )}
                        <small>{event.codes.join(' · ') || 'Sin código'}</small>
                        <SiteLabels sites={event.sites} />
                      </div>
                      <div className="repetitions-event-context">
                        <span>
                          {event.odometer_km == null
                            ? 'Sin lectura de km'
                            : `${kilometers(event.odometer_km)} km`}
                        </span>
                        {event.condition && <span>{event.condition}</span>}
                      </div>
                    </li>
                  ))}
                </ol>
              )}
              {events.length > 10 && (
                <nav className="repetitions-pages" aria-label="Páginas de evidencia">
                  <span>
                    {eventsOffset < events.length
                      ? `${eventsOffset + 1}–${Math.min(eventsOffset + 10, events.length)} de ${events.length}`
                      : 'Página sin salidas'}
                  </span>
                  <div>
                    <button
                      className="button secondary"
                      disabled={!eventsOffset}
                      onClick={() => paginate(Math.max(0, eventsOffset - 10))}
                    >
                      Anteriores
                    </button>
                    <button
                      className="button secondary"
                      disabled={eventsOffset + 10 >= events.length}
                      onClick={() => paginate(eventsOffset + 10)}
                    >
                      Siguientes
                    </button>
                  </div>
                </nav>
              )}
              {eventsOffset >= events.length && eventsOffset > 0 && (
                <button className="text-button" onClick={() => paginate(0)}>
                  Primera página de salidas
                </button>
              )}
            </section>
            <details className="repetitions-reference">
              <summary>Referencia del caso</summary>
              <dl className="repetitions-facts">
                <div>
                  <dt>Familia</dt>
                  <dd>{item.family || 'Sin familia'}</dd>
                </div>
                {!!item.codes.length && (
                  <div>
                    <dt>Códigos del caso</dt>
                    <dd>{item.codes.join(' · ')}</dd>
                  </div>
                )}
                {item.window_km != null && (
                  <div>
                    <dt>Ventana</dt>
                    <dd>{kilometers(item.window_km)} km</dd>
                  </div>
                )}
                {item.quota_quantity != null && (
                  <div>
                    <dt>Cupo base</dt>
                    <dd>{amount(item.quota_quantity, item.unit)}</dd>
                  </div>
                )}
                {item.tolerance_percent != null && (
                  <div>
                    <dt>Tolerancia</dt>
                    <dd>{number(item.tolerance_percent)} %</dd>
                  </div>
                )}
                {item.median_quantity != null && (
                  <div>
                    <dt>Mediana {item.median_scope === 'fleet' ? 'de flota' : 'familiar'}</dt>
                    <dd>
                      {amount(item.median_quantity, item.unit)} · {number(item.median_sample_count)}{' '}
                      buses
                    </dd>
                  </div>
                )}
              </dl>
            </details>
            <footer className="repetitions-actions">
              <PartsLink
                className="button secondary"
                href={`/app/flota/vehiculos/${encodeURIComponent(item.padron)}?${bus}`}
              >
                Abrir ficha del bus <ArrowUpRight size={15} />
              </PartsLink>
              <PartsLink
                className="text-button"
                href={'/app/catalogo/componentes/detalle?' + catalog}
              >
                Configurar componente <ArrowUpRight size={15} />
              </PartsLink>
            </footer>
          </>
        )}
      </div>
    </Modal>
  );
}

export default function RepeatedOutputs() {
  const active = useViewActive();
  const location = useLocation(),
    params = new URL(location, window.location.origin).searchParams;
  const calculation = params.get('repeatedCalculation') || '',
    query = params.get('query') || '';
  const from = params.get('dateFrom') || '',
    to = params.get('dateTo') || '';
  const family = params.getAll('family'),
    component = params.getAll('component'),
    padron = params.getAll('padron'),
    caseType = params.getAll('caseType'),
    severity = params.getAll('severity');
  const offset = offsetOf(params.get('offset')),
    eventsOffset = offsetOf(params.get('repeatedEventsOffset'));
  const selected = params.get('repeatedCase') || '',
    id = Number(selected);
  const sort = params.get('sort') === 'date_desc' ? 'date_desc' : 'priority';
  const [search, setSearch] = useState(query),
    [refreshing, setRefreshing] = useState(false),
    [refreshError, setRefreshError] = useState<Error | null>(null);
  const [more, setMore] = useState(
    Boolean(
      params.getAll('site').length || family.length || severity.length || sort === 'date_desc',
    ),
  );
  const publication = usePublicationState();
  function update(values: Record<string, string | string[]>, replace = false) {
    const next = new URLSearchParams(window.location.search);
    for (const [key, value] of Object.entries(values)) {
      next.delete(key);
      if (Array.isArray(value)) value.forEach((v) => next.append(key, v));
      else if (value) next.set(key, value);
    }
    navigate(root + (next.size ? '?' + next : ''), false, replace);
  }
  useEffect(() => {
    const timer = setTimeout(() => setSearch(query), 250);
    return () => clearTimeout(timer);
  }, [query]);
  const invalidCalculation = Boolean(calculation && !uuid.test(calculation));
  const invalidDates = Boolean(
    (from && !/^\d{4}-\d{2}-\d{2}$/.test(from)) ||
    (to && !/^\d{4}-\d{2}-\d{2}$/.test(to)) ||
    (from && to && from > to),
  );
  const reader = new URLSearchParams({
    query: search,
    sort,
    offset: String(offset),
    limit: '25',
    include_events: 'false',
  });
  params.getAll('site').forEach((v) => reader.append('site', v));
  if (calculation) reader.set('calculation_id', calculation);
  if (params.has('exactSystem')) reader.set('system', params.get('exactSystem')!);
  if (params.has('componentScope')) reader.set('component_scope', params.get('componentScope')!);
  if (from) reader.set('date_from', from);
  if (to) reader.set('date_to', to);
  for (const [key, values] of [
    ['family', family],
    ['component', component],
    ['padron', padron],
    ['case_type', caseType],
    ['severity', severity],
  ] as const)
    values.forEach((v) => reader.append(key, v));
  const list = useQuery({
    queryKey: ['repetitions', reader.toString()],
    enabled: !invalidCalculation && !invalidDates,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    queryFn: ({ signal }) =>
      appApi<RepeatedOutputPanel>('/analisis/salidas-repetidas?' + reader, { signal }),
  });
  const data = list.data,
    resolved = calculation || data?.calculation_id || '';
  useEffect(() => {
    if (!calculation && data?.calculation_id)
      update({ repeatedCalculation: data.calculation_id }, true);
  }, [calculation, data?.calculation_id]);
  const busy = list.isFetching || query !== search || refreshing;
  function filter(values: Record<string, string | string[]>, replace = false) {
    update({ offset: '', repeatedCase: '', repeatedEventsOffset: '', ...values }, replace);
  }
  async function refresh() {
    setRefreshing(true);
    setRefreshError(null);
    try {
      const latest = await appApi<RepeatedOutputPanel>(
        '/analisis/salidas-repetidas?limit=1&include_events=false',
      );
      if (!active.current) return;
      update({
        repeatedCalculation: latest.calculation_id,
        offset: '',
        repeatedCase: '',
        repeatedEventsOffset: '',
      });
      if (latest.calculation_id === calculation && !offset) await list.refetch();
      void publication.refetch();
    } catch (error) {
      setRefreshError(error as Error);
    } finally {
      setRefreshing(false);
    }
  }
  const current = id > 0 && Number.isSafeInteger(id);
  const extra = family.length + severity.length + (sort === 'date_desc' ? 1 : 0);
  const latest = publication.data?.publications?.preventive_status?.calculation_id;
  function open(item: RepeatedOutputCase) {
    if (!busy) update({ repeatedCase: String(item.id), repeatedEventsOffset: '' });
  }
  return (
    <section className="repetitions-view" aria-label="Repeticiones">
      <header className="page-heading">
        <div className="page-title-group">
          <span className="page-title-icon">
            <Repeat2 size={25} />
          </span>
          <div>
            <h1>Repeticiones</h1>
            <p>Revisa salidas cercanas y consumos fuera de lo habitual.</p>
          </div>
        </div>
        <button className="button secondary" disabled={busy} onClick={() => void refresh()}>
          <RefreshCw size={17} />
          Actualizar datos
        </button>
      </header>
      {latest && calculation && latest !== calculation && (
        <p className="repetitions-update" role="status">
          Hay una versión más reciente.{' '}
          <button className="text-button" disabled={refreshing} onClick={() => void refresh()}>
            Actualizar datos
          </button>
        </p>
      )}
      {refreshError && <ErrorBox error={refreshError} retry={() => void refresh()} />}
      <section className="repetitions-panel" aria-label="Filtros de repeticiones">
        <div className="repetitions-filters">
          <label className="repetitions-search">
            Buscar
            <span>
              <Search size={17} />
              <input
                maxLength={200}
                value={query}
                placeholder="Componente, producto, padrón u OT…"
                title={searchHint}
                onChange={(e) => filter({ query: e.target.value }, true)}
              />
            </span>
          </label>
          <label>
            Desde
            <input
              type="date"
              value={from}
              onChange={(e) => filter({ dateFrom: e.target.value })}
            />
          </label>
          <label>
            Hasta
            <input type="date" value={to} onChange={(e) => filter({ dateTo: e.target.value })} />
          </label>
          <MultiSelectFilter
            label="Componente"
            emptyLabel="Todos"
            options={(data?.components || []).map((value) => ({ value, label: value }))}
            selected={component}
            onChange={(v) => filter({ component: v })}
          />
          <MultiSelectFilter
            label="Padrón"
            emptyLabel="Todos"
            options={(data?.padrones || []).map((value) => ({ value, label: value }))}
            selected={padron}
            onChange={(v) => filter({ padron: v })}
          />
          <MultiSelectFilter
            label="Tipo de caso"
            emptyLabel="Todos"
            options={data?.case_types || []}
            selected={caseType}
            onChange={(v) => filter({ caseType: v })}
          />
          <div className="repetitions-filter-actions">
            <button
              className="button secondary"
              aria-expanded={more}
              onClick={() => setMore(!more)}
            >
              <ListFilter size={17} />
              Más filtros{extra > 0 && ` (${extra})`}
            </button>
            <button
              className="text-button"
              onClick={() =>
                filter({
                  query: '',
                  dateFrom: '',
                  dateTo: '',
                  site: [],
                  family: [],
                  component: [],
                  padron: [],
                  caseType: [],
                  severity: [],
                  sort: '',
                  componentScope: '',
                  exactSystem: '',
                })
              }
            >
              Limpiar
            </button>
          </div>
        </div>
        {more && (
          <div className="repetitions-extra">
            <SiteFilter
              calculation={calculation}
              selected={params.getAll('site')}
              onChange={(v) => filter({ site: v })}
            />
            <MultiSelectFilter
              label="Familia"
              emptyLabel="Todas"
              options={(data?.families || []).map((value) => ({ value, label: value }))}
              selected={family}
              onChange={(v) => filter({ family: v })}
            />
            <MultiSelectFilter
              label="Prioridad"
              emptyLabel="Todas"
              options={data?.severities || []}
              selected={severity}
              onChange={(v) => filter({ severity: v })}
            />
            <label>
              Ordenar
              <select
                aria-label="Ordenar casos"
                value={sort}
                onChange={(e) => filter({ sort: e.target.value })}
              >
                <option value="priority">Mayor prioridad primero</option>
                <option value="date_desc">Más recientes primero</option>
              </select>
            </label>
          </div>
        )}
      </section>
      {params.has('exactSystem') && (
        <button className="analysis-scope-filter" onClick={() => filter({ exactSystem: '' })}>
          Sistema: {params.get('exactSystem') || 'Sin sistema'} ×
        </button>
      )}
      <AnalysisScopeFilter
        value={params.get('componentScope')}
        clear={() => filter({ componentScope: '' })}
      />
      {invalidCalculation || invalidDates ? (
        <ErrorBox
          error={
            new Error(
              invalidCalculation
                ? 'La versión indicada no es válida. Abre la versión actual.'
                : 'Revisa el período: Desde no puede superar Hasta y las fechas deben ser válidas.',
            )
          }
        />
      ) : list.error ? (
        <ErrorBox error={list.error} retry={() => void list.refetch()} />
      ) : !data ? (
        <Empty title="Consultando casos…" />
      ) : (
        <section className="repetitions-panel" aria-label="Casos de repeticiones">
          <div className="repetitions-list-heading">
            <strong>
              {number(data.total)} {data.total === 1 ? 'caso' : 'casos'}
              {busy ? ' · Actualizando…' : ''}
            </strong>
            <span>{sort === 'priority' ? 'Por prioridad' : 'Más recientes primero'}</span>
          </div>
          {!data.items.length ? (
            <Empty
              title={data.total ? 'Esta página no tiene casos' : 'Sin casos para esta consulta'}
            />
          ) : (
            <div className="table-scroll">
              <table className="repetitions-table">
                <thead>
                  <tr>
                    <th>Componente</th>
                    <th>Bus</th>
                    <th>Motivo</th>
                    <th>Prioridad</th>
                    <th>Resultado</th>
                    <th aria-label="Detalle" />
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((item) => (
                    <tr
                      key={item.id}
                      onClick={() => open(item)}
                      className={String(item.id) === selected ? 'selected' : ''}
                    >
                      <td>
                        <button
                          id={'repetition-' + item.id}
                          className="repetitions-trigger"
                          disabled={busy}
                          aria-label={`Abrir caso de ${item.component} del padrón ${item.padron}`}
                          onClick={(e) => {
                            e.stopPropagation();
                            open(item);
                          }}
                        >
                          <strong>{item.component}</strong>
                          <small>{item.system || 'Sin sistema'}</small>
                        </button>
                      </td>
                      <td>
                        <strong>Padrón {item.padron}</strong>
                        <small>{item.family}</small>
                      </td>
                      <td>
                        {knownType(item)}
                        <small>
                          {item.incomplete
                            ? 'Datos por revisar'
                            : `${number(item.event_count)} eventos`}
                        </small>
                      </td>
                      <td>
                        <Priority value={item.severity} />
                      </td>
                      <td>
                        <CaseResult item={item} />
                        <small>
                          {item.window_km != null
                            ? `Al ${date(item.end_date)}`
                            : `${date(item.start_date)} — ${date(item.end_date)}`}
                        </small>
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
          <nav className="repetitions-pages" aria-label="Páginas de casos">
            <span>
              {data.total && data.items.length
                ? `${offset + 1}–${Math.min(offset + 25, data.total)} de ${number(data.total)}`
                : '0 resultados'}
            </span>
            <div>
              {offset > 0 && offset >= data.total && (
                <button
                  className="text-button"
                  onClick={() => update({ offset: '', repeatedCase: '', repeatedEventsOffset: '' })}
                >
                  Primera página
                </button>
              )}
              <button
                className="button secondary"
                disabled={!offset || busy}
                onClick={() =>
                  update({
                    offset: String(Math.max(0, offset - 25)),
                    repeatedCase: '',
                    repeatedEventsOffset: '',
                  })
                }
              >
                Anterior
              </button>
              <button
                className="button secondary"
                disabled={offset + 25 >= data.total || busy}
                onClick={() =>
                  update({
                    offset: String(offset + 25),
                    repeatedCase: '',
                    repeatedEventsOffset: '',
                  })
                }
              >
                Siguiente
              </button>
            </div>
          </nav>
        </section>
      )}
      {(invalidCalculation || list.error) && (
        <button
          className="button secondary repetitions-current"
          disabled={refreshing}
          onClick={() => void refresh()}
        >
          Abrir versión actual
        </button>
      )}
      {selected && !current && (
        <ErrorBox error={new Error('El identificador del caso no es válido.')} />
      )}
      {current && resolved && !invalidCalculation && (
        <CaseDetail
          key={resolved + ':' + id}
          id={id}
          calculation={resolved}
          eventsOffset={eventsOffset}
          returnTo={location}
          close={() => update({ repeatedCase: '', repeatedEventsOffset: '' })}
          paginate={(value) => update({ repeatedEventsOffset: String(value) })}
        />
      )}
    </section>
  );
}
