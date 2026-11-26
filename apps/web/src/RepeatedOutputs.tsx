import { kilometers } from './distanceFormat';
import { useEffect, useState } from 'react';
import { useQuery, type UseQueryResult } from '@tanstack/react-query';
import { ArrowUpRight, ChevronRight, ListFilter, RefreshCw, Repeat2, Search } from 'lucide-react';
import {
  appApi,
  date,
  number,
  type RepeatedOutputCase,
  type RepeatedOutputEvent,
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
import { fleetPageCaption, fleetPageState } from './listControls';
import { usePublicationState } from './publicationState';
import {
  outputCalculationValid,
  outputDatesValid,
  outputDetailId,
  outputPageSize,
} from './dataOutputsRead';
import { nonnegativePageOffset } from './pageOffset';
import './styles/repeated-outputs.css';

const root = '/app/datos/salidas/repeticiones';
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

const pairCaseTypes = new Set(['REPEATED', 'CLOSE_OUTPUT']);

function CaseResult({ item }: { item: RepeatedOutputCase }) {
  if (pairCaseTypes.has(item.case_type))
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

function PairCaseHero({ item }: { item: RepeatedOutputCase }) {
  const km = item.km_between;
  return (
    <div className="repetitions-hero">
      <span>{km != null ? 'Recorrido entre salidas' : 'Tiempo entre salidas'}</span>
      <strong>
        {km != null ? (
          <>
            {kilometers(km)} <small>km</small>
          </>
        ) : item.days_between != null ? (
          <>
            {number(item.days_between)} <small>días</small>
          </>
        ) : (
          <span className="repetitions-missing">Intervalo no calculable</span>
        )}
      </strong>
    </div>
  );
}

function QuantityCaseHero({ item }: { item: RepeatedOutputCase }) {
  return (
    <div className="repetitions-hero">
      <span>{item.window_km != null ? 'Cantidad en la ventana' : 'Cantidad registrada'}</span>
      <strong>
        {item.quantity_total != null ? (
          <>
            {quantity.format(item.quantity_total)} <small>{item.unit || 'Sin unidad'}</small>
          </>
        ) : (
          <span className="repetitions-missing">Cantidad no comparable</span>
        )}
      </strong>
    </div>
  );
}

function PairCaseMetrics({ item }: { item: RepeatedOutputCase }) {
  return (
    <>
      {item.km_between != null && item.days_between != null && (
        <div>
          <dt>Tiempo entre salidas</dt>
          <dd>{number(item.days_between)} días</dd>
        </div>
      )}
      {item.frequency_km != null && (
        <div>
          <dt>Frecuencia de referencia</dt>
          <dd>{kilometers(item.frequency_km)} km</dd>
        </div>
      )}
      {item.life_percent != null && (
        <div>
          <dt>Recorrido / referencia</dt>
          <dd>{number(item.life_percent)} %</dd>
        </div>
      )}
    </>
  );
}

function LimitCaseMetrics({ item }: { item: RepeatedOutputCase }) {
  return (
    <>
      {item.effective_limit != null && (
        <div>
          <dt>Límite aplicado</dt>
          <dd>{amount(item.effective_limit, item.unit)}</dd>
        </div>
      )}
      {item.excess_quantity != null && (
        <div>
          <dt>Exceso</dt>
          <dd>{amount(item.excess_quantity, item.unit)}</dd>
        </div>
      )}
      {item.usage_percent != null && (
        <div>
          <dt>Uso del límite</dt>
          <dd>{number(item.usage_percent)} %</dd>
        </div>
      )}
    </>
  );
}

function CaseIssues({ item }: { item: RepeatedOutputCase }) {
  return (
    <>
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
    </>
  );
}

function CaseOutputEvent({ event }: { event: RepeatedOutputEvent }) {
  return (
    <li>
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
          {event.odometer_km == null ? 'Sin lectura de km' : `${kilometers(event.odometer_km)} km`}
        </span>
        {event.condition && <span>{event.condition}</span>}
      </div>
    </li>
  );
}

type CaseEventPages = { eventsOffset: number; paginate: (offset: number) => void };
const evidenceLimit = 10;

function CaseEventPagination({
  total,
  eventsOffset,
  paginate,
}: CaseEventPages & { total: number }) {
  if (total <= evidenceLimit) return null;
  const controls = fleetPageState(total, eventsOffset, evidenceLimit, false);
  return (
    <nav className="repetitions-pages" aria-label="Páginas de evidencia">
      <span>
        {controls.range ? fleetPageCaption(controls.range, String(total)) : 'Página sin salidas'}
      </span>
      <div>
        <button
          className="button secondary"
          disabled={controls.previousDisabled}
          onClick={() => paginate(controls.previous)}
        >
          Anteriores
        </button>
        <button
          className="button secondary"
          disabled={controls.nextDisabled}
          onClick={() => paginate(controls.next)}
        >
          Siguientes
        </button>
      </div>
    </nav>
  );
}

function caseEvidencePeriod(item: RepeatedOutputCase) {
  return item.window_km != null
    ? `Al ${date(item.end_date)}`
    : `${date(item.start_date)} — ${date(item.end_date)}`;
}

function CaseEvidence({
  item,
  eventsOffset,
  paginate,
}: CaseEventPages & { item: RepeatedOutputCase }) {
  const events = item.events || [];
  return (
    <section className="repetitions-evidence" aria-label="Salidas del caso">
      <header>
        <h3>Salidas comparadas</h3>
        <span>
          {number(item.event_count)} eventos · {caseEvidencePeriod(item)}
        </span>
      </header>
      {events.length ? (
        <ol start={eventsOffset + 1}>
          {events.slice(eventsOffset, eventsOffset + evidenceLimit).map((event, index) => (
            <CaseOutputEvent key={`${event.date}:${event.work_order}:${index}`} event={event} />
          ))}
        </ol>
      ) : (
        <Empty title="Sin evidencia de salidas disponible" />
      )}
      <CaseEventPagination eventsOffset={eventsOffset} total={events.length} paginate={paginate} />
      {eventsOffset >= events.length && eventsOffset > 0 && (
        <button className="text-button" onClick={() => paginate(0)}>
          Primera página de salidas
        </button>
      )}
    </section>
  );
}

function CaseReference({ item }: { item: RepeatedOutputCase }) {
  return (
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
              {amount(item.median_quantity, item.unit)} · {number(item.median_sample_count)} buses
            </dd>
          </div>
        )}
      </dl>
    </details>
  );
}

function CaseDetailLinks({
  item,
  calculation,
  returnTo,
}: {
  item: RepeatedOutputCase;
  calculation: string;
  returnTo: string;
}) {
  const catalog = new URLSearchParams({
    entity_component: item.component || '',
    entity_system: item.system || '',
    repeatedReturn: returnTo,
  });
  const bus = new URLSearchParams({ vehicleCalculation: calculation, repeatedReturn: returnTo });
  return (
    <footer className="repetitions-actions">
      <PartsLink
        className="button secondary"
        href={`/app/flota/vehiculos/${encodeURIComponent(item.padron)}?${bus}`}
      >
        Abrir ficha del bus <ArrowUpRight size={15} />
      </PartsLink>
      <PartsLink className="text-button" href={'/app/catalogo/componentes/detalle?' + catalog}>
        Configurar componente <ArrowUpRight size={15} />
      </PartsLink>
    </footer>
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
            {pairCaseTypes.has(item.case_type) ? (
              <>
                <PairCaseHero item={item} />
                <dl className="repetitions-metrics">
                  <PairCaseMetrics item={item} />
                </dl>
              </>
            ) : (
              <>
                <QuantityCaseHero item={item} />
                <dl className="repetitions-metrics">
                  <LimitCaseMetrics item={item} />
                </dl>
              </>
            )}
            <CaseIssues item={item} />
            <CaseEvidence item={item} eventsOffset={eventsOffset} paginate={paginate} />
            <CaseReference item={item} />
            <CaseDetailLinks item={item} calculation={calculation} returnTo={returnTo} />
          </>
        )}
      </div>
    </Modal>
  );
}

const casesPath = '/analisis/salidas-repetidas';

function readRepeatedScope(params: URLSearchParams) {
  const text = (key: string) => params.get(key) || '';
  return {
    calculation: text('repeatedCalculation'),
    query: text('query'),
    from: text('dateFrom'),
    to: text('dateTo'),
    site: params.getAll('site'),
    family: params.getAll('family'),
    component: params.getAll('component'),
    padron: params.getAll('padron'),
    caseType: params.getAll('caseType'),
    severity: params.getAll('severity'),
    offset: nonnegativePageOffset(params.get('offset')),
    eventsOffset: nonnegativePageOffset(params.get('repeatedEventsOffset')),
    selected: text('repeatedCase'),
    sort: params.get('sort') === 'date_desc' ? 'date_desc' : 'priority',
    exactSystem: params.get('exactSystem'),
    componentScope: params.get('componentScope'),
  };
}

type RepeatedScope = ReturnType<typeof readRepeatedScope>;

function updateRepeatedQuery(values: Record<string, string | string[]>, replace = false) {
  const next = new URLSearchParams(window.location.search);
  for (const [key, value] of Object.entries(values)) {
    next.delete(key);
    if (Array.isArray(value)) value.forEach((entry) => next.append(key, entry));
    else if (value) next.set(key, value);
  }
  navigate(root + (next.size ? '?' + next : ''), false, replace);
}

const closeCase = { repeatedCase: '', repeatedEventsOffset: '' };

function filterRepeated(values: Record<string, string | string[]>, replace = false) {
  updateRepeatedQuery({ offset: '', ...closeCase, ...values }, replace);
}

function repeatedRequest(filters: RepeatedScope, search: string) {
  const reader = new URLSearchParams({
    query: search,
    sort: filters.sort,
    offset: String(filters.offset),
    limit: String(outputPageSize),
    include_events: 'false',
  });
  filters.site.forEach((site) => reader.append('site', site));
  if (filters.calculation) reader.set('calculation_id', filters.calculation);
  if (filters.exactSystem !== null) reader.set('system', filters.exactSystem);
  if (filters.componentScope !== null) reader.set('component_scope', filters.componentScope);
  if (filters.from) reader.set('date_from', filters.from);
  if (filters.to) reader.set('date_to', filters.to);
  for (const [name, values] of [
    ['family', filters.family],
    ['component', filters.component],
    ['padron', filters.padron],
    ['case_type', filters.caseType],
    ['severity', filters.severity],
  ] as const)
    values.forEach((entry) => reader.append(name, entry));
  return reader.toString();
}

function useRepeatedList(filters: RepeatedScope, enabled: boolean) {
  const { query, calculation } = filters;
  const [search, setSearch] = useState(query);
  useEffect(() => {
    const timer = setTimeout(() => setSearch(query), 250);
    return () => clearTimeout(timer);
  }, [query]);
  const reader = repeatedRequest(filters, search);
  const list = useQuery({
    queryKey: ['repetitions', reader],
    enabled,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    queryFn: ({ signal }) => appApi<RepeatedOutputPanel>(`${casesPath}?${reader}`, { signal }),
  });
  const published = list.data?.calculation_id;
  useEffect(() => {
    if (!calculation && published) updateRepeatedQuery({ repeatedCalculation: published }, true);
  }, [calculation, published]);
  return { list, resolved: calculation || published, searchPending: query !== search };
}

function useRepeatedPublication(scope: RepeatedScope, refetchList: () => Promise<unknown>) {
  const active = useViewActive();
  const { calculation, offset } = scope;
  const [refreshing, setRefreshing] = useState(false);
  const [refreshError, setRefreshError] = useState<Error | null>(null);
  const publication = usePublicationState();
  const latest = publication.data?.publications?.preventive_status?.calculation_id;
  async function refresh() {
    setRefreshing(true);
    setRefreshError(null);
    try {
      const version = await appApi<RepeatedOutputPanel>(
        `${casesPath}?limit=1&include_events=false`,
      );
      if (!active.current) return;
      filterRepeated({ repeatedCalculation: version.calculation_id });
      if (version.calculation_id === calculation && !offset) await refetchList();
      void publication.refetch();
    } catch (error) {
      setRefreshError(error as Error);
    } finally {
      setRefreshing(false);
    }
  }
  return { refreshing, refreshError, latest, refresh };
}

type RepeatedFilterProps = { scope: RepeatedScope; data?: RepeatedOutputPanel };
function caseFilterOptions(values?: string[]) {
  return (values || []).map((value) => ({ value, label: value }));
}
function RepeatedFilters({ scope, data }: RepeatedFilterProps) {
  const { query, from, to, component, padron, caseType, family, severity, sort, site } = scope;
  const extra = family.length + severity.length + Number(sort === 'date_desc');
  const [more, setMore] = useState(Boolean(site.length || extra));
  const filter = filterRepeated;
  return (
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
          <input type="date" value={from} onChange={(e) => filter({ dateFrom: e.target.value })} />
        </label>
        <label>
          Hasta
          <input type="date" value={to} onChange={(e) => filter({ dateTo: e.target.value })} />
        </label>
        <MultiSelectFilter
          label="Componente"
          emptyLabel="Todos"
          options={caseFilterOptions(data?.components)}
          selected={component}
          onChange={(v) => filter({ component: v })}
        />
        <MultiSelectFilter
          label="Padrón"
          emptyLabel="Todos"
          options={caseFilterOptions(data?.padrones)}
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
          <button className="button secondary" aria-expanded={more} onClick={() => setMore(!more)}>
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

      {more && <RepeatedExtraFilters scope={scope} data={data} />}
    </section>
  );
}

function RepeatedExtraFilters({ scope, data }: RepeatedFilterProps) {
  const { calculation, family, severity, sort, site } = scope;
  const filter = filterRepeated;
  return (
    <div className="repetitions-extra">
      <SiteFilter calculation={calculation} selected={site} onChange={(v) => filter({ site: v })} />
      <MultiSelectFilter
        label="Familia"
        emptyLabel="Todas"
        options={caseFilterOptions(data?.families)}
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
  );
}

function InheritedRepeatedScope({ scope }: { scope: RepeatedScope }) {
  const filter = filterRepeated;
  return (
    <>
      {scope.exactSystem !== null && (
        <button className="analysis-scope-filter" onClick={() => filter({ exactSystem: '' })}>
          Sistema: {scope.exactSystem || 'Sin sistema'} ×
        </button>
      )}
      <AnalysisScopeFilter
        value={scope.componentScope}
        clear={() => filter({ componentScope: '' })}
      />
    </>
  );
}

function RepeatedRow({
  item,
  selected,
  busy,
  open,
}: {
  item: RepeatedOutputCase;
  selected: boolean;
  busy: boolean;
  open: () => void;
}) {
  return (
    <tr onClick={open} className={selected ? 'selected' : ''}>
      <td>
        <button
          id={'repetition-' + item.id}
          className="repetitions-trigger"
          disabled={busy}
          aria-label={`Abrir caso de ${item.component} del padrón ${item.padron}`}
          onClick={(e) => {
            e.stopPropagation();
            open();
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
          {item.incomplete ? 'Datos por revisar' : `${number(item.event_count)} eventos`}
        </small>
      </td>
      <td>
        <Priority value={item.severity} />
      </td>
      <td>
        <CaseResult item={item} />
        <small>{caseEvidencePeriod(item)}</small>
      </td>
      <td>
        <ChevronRight size={17} />
      </td>
    </tr>
  );
}

function RepeatedCaseTable({
  data,
  busy,
  selected,
}: {
  data: RepeatedOutputPanel;
  busy: boolean;
  selected: string;
}) {
  if (!data.items.length)
    return (
      <Empty title={data.total ? 'Esta página no tiene casos' : 'Sin casos para esta consulta'} />
    );
  return (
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
            <RepeatedRow
              key={item.id}
              item={item}
              busy={busy}
              selected={selected === String(item.id)}
              open={() => {
                if (!busy)
                  updateRepeatedQuery({ repeatedCase: String(item.id), repeatedEventsOffset: '' });
              }}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RepeatedPages({
  data,
  offset,
  busy,
}: {
  data: RepeatedOutputPanel;
  offset: number;
  busy: boolean;
}) {
  const controls = fleetPageState(data.total, offset, outputPageSize, busy);
  const range = data.items.length ? controls.range : null;
  return (
    <nav className="repetitions-pages" aria-label="Páginas de casos">
      <span>{fleetPageCaption(range, number(data.total))}</span>
      <div>
        {offset > 0 && offset >= data.total && (
          <button className="text-button" onClick={() => filterRepeated({})}>
            Primera página
          </button>
        )}
        <button
          className="button secondary"
          disabled={controls.previousDisabled}
          onClick={() => filterRepeated({ offset: String(controls.previous) })}
        >
          Anterior
        </button>
        <button
          className="button secondary"
          disabled={controls.nextDisabled}
          onClick={() => filterRepeated({ offset: String(controls.next) })}
        >
          Siguiente
        </button>
      </div>
    </nav>
  );
}

function RepeatedReadout({
  list,
  queryError,
  busy,
  scope,
}: {
  list: UseQueryResult<RepeatedOutputPanel>;
  queryError: string | null;
  busy: boolean;
  scope: RepeatedScope;
}) {
  const { data, error, refetch } = list;
  if (queryError) return <ErrorBox error={new Error(queryError)} />;
  if (error) return <ErrorBox error={error} retry={() => void refetch()} />;
  if (!data) return <Empty title="Consultando casos…" />;
  return (
    <section className="repetitions-panel" aria-label="Casos de repeticiones">
      <div className="repetitions-list-heading">
        <strong>
          {number(data.total)} {data.total === 1 ? 'caso' : 'casos'}
          {busy ? ' · Actualizando…' : ''}
        </strong>
        <span>{scope.sort === 'priority' ? 'Por prioridad' : 'Más recientes primero'}</span>
      </div>
      <RepeatedCaseTable data={data} busy={busy} selected={scope.selected} />
      <RepeatedPages data={data} offset={scope.offset} busy={busy} />
    </section>
  );
}

function RepeatedBookmark({
  scope,
  resolved,
  invalidCalculation,
  returnTo,
}: {
  scope: RepeatedScope;
  resolved?: string;
  invalidCalculation: boolean;
  returnTo: string;
}) {
  if (!scope.selected) return null;
  const id = outputDetailId(scope.selected);
  if (id === null) return <ErrorBox error={new Error('El identificador del caso no es válido.')} />;
  if (!resolved || invalidCalculation) return null;
  return (
    <CaseDetail
      key={`${resolved}:${id}`}
      id={id}
      calculation={resolved}
      eventsOffset={scope.eventsOffset}
      returnTo={returnTo}
      close={() => updateRepeatedQuery(closeCase)}
      paginate={(value) => updateRepeatedQuery({ repeatedEventsOffset: String(value) })}
    />
  );
}

function RepeatedPublicationNotice({
  calculation,
  status,
}: {
  calculation: string;
  status: ReturnType<typeof useRepeatedPublication>;
}) {
  const { latest, refreshing, refresh } = status;
  if (!latest || !calculation || latest === calculation) return null;
  return (
    <p className="repetitions-update" role="status">
      Hay una versión más reciente.{' '}
      <button className="text-button" disabled={refreshing} onClick={() => void refresh()}>
        Actualizar datos
      </button>
    </p>
  );
}

function repeatedQueryError(scope: RepeatedScope, invalidCalculation: boolean) {
  if (invalidCalculation) return 'La versión indicada no es válida. Abre la versión actual.';
  if (!outputDatesValid(scope.from, scope.to))
    return 'Revisa el período: Desde no puede superar Hasta y las fechas deben ser válidas.';
  return null;
}

export default function RepeatedOutputs() {
  const location = useLocation();
  const scope = readRepeatedScope(new URL(location, window.location.origin).searchParams);
  const invalidCalculation = !outputCalculationValid(scope.calculation);
  const queryError = repeatedQueryError(scope, invalidCalculation);
  const { list, resolved, searchPending } = useRepeatedList(scope, !queryError);
  const publication = useRepeatedPublication(scope, list.refetch);
  const { refreshing, refreshError, refresh } = publication;
  const busy = list.isFetching || searchPending || refreshing;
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
          <RefreshCw size={17} /> Actualizar datos
        </button>
      </header>
      <RepeatedPublicationNotice calculation={scope.calculation} status={publication} />
      {refreshError && <ErrorBox error={refreshError} retry={() => void refresh()} />}
      <RepeatedFilters scope={scope} data={list.data} />
      <InheritedRepeatedScope scope={scope} />
      <RepeatedReadout list={list} queryError={queryError} busy={busy} scope={scope} />
      {(invalidCalculation || list.error) && (
        <button
          className="button secondary repetitions-current"
          disabled={refreshing}
          onClick={() => void refresh()}
        >
          Abrir versión actual
        </button>
      )}
      <RepeatedBookmark
        scope={scope}
        resolved={resolved}
        invalidCalculation={invalidCalculation}
        returnTo={location}
      />
    </section>
  );
}
