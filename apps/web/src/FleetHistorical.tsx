import { useEffect, useMemo, useRef, useState } from 'react';
import { useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import { ChevronRight, History, RefreshCw } from 'lucide-react';
import { appApi, date, number } from './api';
import { useLocation, useViewActive } from './navigation';
import { historicalLifeTitle } from './reorganization';
import { queryParams, sameReadScope } from './queryFilters';
import type {
  HistoricalCondition,
  HistoricalGrouping,
  HistoricalLifePanel,
  HistoricalSummary,
} from './historicalLifeApi';
import { HistoricalPicker, historicalIdentity, type HistoricalIdentity } from './HistoricalPicker';
import { QuantityRates } from './HistoricalLife';
import { FleetHistoricalFilters } from './FleetHistoricalFilters';
import { HistoricalHeadline, HistoricalConditionComparison } from './FleetHistoricalSummary';
import { Intervals } from './FleetHistoricalIntervals';
import { clearHistoryDetail, historyRequest, updateHistoryQuery } from './fleetHistoricalQuery';
import { fleetOffset } from './listControls';
import {
  historicalFrequency as frequency,
  historicalMedian,
  historyConditionLabels as labels,
} from './fleetHistoricalLabels';
import { FleetPager } from './FleetPager';
import { Empty, ErrorBox } from './ui';
import { usePublicationState } from './publicationState';
import { PartsLink, safePartsReturn } from './FleetPartsNavigation';
import './styles/fleet-historical.css';

const scopeKey = (item: HistoricalSummary) =>
  JSON.stringify([item.family, item.code, item.condition]);
const groupingNames = { family: 'familia', code: 'código', family_code: 'familia y código' };
const emptySelection = { component: '', system: '', family: '', code: '', condition: 'GLOBAL' };

function historicalCondition(raw: string | null): HistoricalCondition {
  return raw === 'NUEVO' || raw === 'REPARADO' ? raw : 'GLOBAL';
}

function historicalGrouping(raw: string | null): HistoricalGrouping {
  return raw === 'code' || raw === 'family_code' ? raw : 'family';
}

function historyLocation(location: string) {
  const params = new URL(location, window.location.origin).searchParams;
  const systems = params.getAll('system');
  const components = params.getAll('component').map((component, index) => ({
    component: component.trim().toUpperCase(),
    system: (systems[index] ?? '').trim().toUpperCase(),
  }));
  return {
    params,
    calculation: params.get('historyCalculation') || '',
    component: components[0]?.component || '',
    system: (systems[0] || '').trim().toUpperCase(),
    components: [...new Map(components.map((item) => [historicalIdentity(item), item])).values()],
    family: params.get('family') || '',
    codes: [
      ...new Set(
        params
          .getAll('code')
          .map((code) => code.trim().toUpperCase())
          .filter(Boolean),
      ),
    ].sort(),
    sites: params.getAll('site'),
    condition: historicalCondition(params.get('condition')),
    group: historicalGrouping(params.get('groupBy')),
    offset: fleetOffset(params.get('offset')),
  };
}

type Filters = ReturnType<typeof historyLocation>;

function makeReportRequest(filters: Filters, calculation: string, offset: number, reset = false) {
  const { component, system, family, codes, condition } = filters;
  return historyRequest({
    calculation_id: calculation,
    ...(reset ? emptySelection : { component, system, family, code: codes, condition }),
    site: filters.sites,
    group_by: filters.group,
    offset: String(offset),
    limit: '25',
  });
}

function useHistoricalReport(filters: Filters) {
  const request = makeReportRequest(filters, filters.calculation, filters.offset);
  const query = useQuery({
    queryKey: ['historical-life', 'fleet', request],
    queryFn: async ({ signal }) => ({
      request,
      panel: await appApi<HistoricalLifePanel>('/analisis/vida-historica?' + request, { signal }),
    }),
    placeholderData: (previous) =>
      previous?.panel.calculation_id === filters.calculation ? previous : undefined,
    staleTime: Infinity,
    retry: false,
  });
  const source = query.data;
  const previousParams = new URLSearchParams(source?.request);
  return {
    ...query,
    data: source?.panel,
    sameComponent:
      (previousParams.get('component') || '') === filters.component &&
      (previousParams.get('system') || '') === filters.system,
    sameScope: Boolean(
      source && (!query.isPlaceholderData || sameReadScope(source.request, request)),
    ),
  };
}

type Report = ReturnType<typeof useHistoricalReport>;

function usePickerFallback(filters: Filters, enabled: boolean) {
  return useQuery({
    queryKey: ['historical-life', 'fleet-picker', filters.calculation],
    queryFn: ({ signal }) =>
      appApi<HistoricalLifePanel>(
        '/analisis/vida-historica?' +
          queryParams({ calculation_id: filters.calculation, limit: '1' }),
        { signal },
      ),
    enabled,
    staleTime: Infinity,
    retry: false,
  });
}

function usePinReport(filters: Filters, report: Report) {
  const client = useQueryClient();
  const data = report.data;
  const placeholder = report.isPlaceholderData;
  const updatedAt = report.dataUpdatedAt;
  useEffect(() => {
    if (filters.calculation || !data?.calculation_id || placeholder) return;
    const request = makeReportRequest(filters, data.calculation_id, filters.offset);
    client.setQueryData(
      ['historical-life', 'fleet', request],
      { request, panel: data },
      { updatedAt },
    );
    updateHistoryQuery({ historyCalculation: data.calculation_id }, false);
  }, [filters, data, placeholder, updatedAt, client]);
}

function useHistoryRefresh(filters: Filters, failedSelection: boolean) {
  const active = useViewActive();
  const client = useQueryClient();
  const [refreshing, setRefreshing] = useState(false);
  const [refreshError, setRefreshError] = useState<Error | null>(null);
  async function refresh() {
    setRefreshing(true);
    setRefreshError(null);
    try {
      const request = makeReportRequest(filters, '', 0, failedSelection);
      const next = await appApi<HistoricalLifePanel>('/analisis/vida-historica?' + request);
      if (!active.current) return;
      const pinned = makeReportRequest(filters, next.calculation_id, 0, failedSelection);
      client.setQueryData(['historical-life', 'fleet', pinned], { request: pinned, panel: next });
      updateHistoryQuery({
        ...(failedSelection
          ? { component: null, system: null, family: null, code: null, condition: null }
          : {}),
        historyCalculation: next.calculation_id,
        offset: null,
      });
    } catch (error) {
      setRefreshError(error as Error);
    } finally {
      setRefreshing(false);
    }
  }
  return { refreshing, refreshError, setRefreshError, refresh };
}

type RefreshState = ReturnType<typeof useHistoryRefresh>;
type Picker = ReturnType<typeof usePickerFallback>;

function HistoryHeader({
  calculation,
  busy,
  refreshState,
}: {
  calculation: string;
  busy: boolean;
  refreshState: RefreshState;
}) {
  const publication = usePublicationState();
  const latest = publication.data?.publications?.preventive_status?.calculation_id;
  const newer = calculation && latest && latest !== calculation;
  const { refreshing, refresh } = refreshState;
  return (
    <>
      <header className="history-heading">
        <div className="page-title-group">
          <span className="page-title-icon">
            <History size={24} />
          </span>
          <div>
            <h1>{historicalLifeTitle}</h1>
            <p>Compara los recorridos observados entre salidas de un componente.</p>
          </div>
        </div>
        <button
          className="button secondary"
          disabled={refreshing || busy}
          onClick={() => void refresh()}
        >
          <RefreshCw size={17} className={refreshing ? 'spin' : ''} /> Actualizar datos
        </button>
      </header>
      {newer && (
        <div className="notice history-publication">
          Hay una publicación más reciente. Pulsa Actualizar datos para consultarla.
        </div>
      )}
    </>
  );
}

function HistoryErrors({
  report,
  picker,
  refreshState,
}: {
  report: Report;
  picker: Picker;
  refreshState: RefreshState;
}) {
  if (refreshState.refreshError)
    return <ErrorBox error={refreshState.refreshError} retry={() => void refreshState.refresh()} />;
  if (!report.error) return null;
  return (
    <ErrorBox
      error={report.error}
      retry={() => {
        void report.refetch();
        if (picker.isError) void picker.refetch();
      }}
    />
  );
}

function chooseHistoryComponents(items: HistoricalIdentity[], filters: Filters) {
  const current = historicalIdentity(filters);
  const active = items.find((item) => historicalIdentity(item) === current);
  const ordered = active ? [active, ...items.filter((item) => item !== active)] : items;
  writeHistoryComponents(ordered, !active);
}

function writeHistoryComponents(items: HistoricalIdentity[], activeChanged: boolean) {
  updateHistoryQuery(
    {
      component: items.map((item) => item.component),
      system: items.map((item) => item.system),
      ...(activeChanged ? { family: null, code: null } : {}),
    },
    activeChanged,
    true,
  );
}

function HistoryControls({
  filters,
  report,
  picker,
  refreshState,
}: {
  filters: Filters;
  report: Report;
  picker: Picker;
  refreshState: RefreshState;
}) {
  const data = report.data;
  const options = data?.component_options ?? picker.data?.component_options ?? [];
  const { component, system, calculation, sites, family, codes, condition, group, offset } =
    filters;
  const selected = filters.components.filter((item) =>
    options.some((option) => historicalIdentity(option) === historicalIdentity(item)),
  );
  const filtersMatch = data && !data.selection_required && report.sameComponent;
  return (
    <div className="history-controls-panel">
      <HistoricalPicker
        value={{ component, system }}
        options={options}
        multiple={{
          selected,
          onChange: (items) => {
            refreshState.setRefreshError(null);
            chooseHistoryComponents(items, filters);
          },
        }}
        disabled={refreshState.refreshing || !options.length}
      />
      {filtersMatch && (
        <FleetHistoricalFilters
          data={data}
          calculation={calculation}
          sites={sites}
          family={family}
          codes={codes}
          condition={condition}
          group={group}
          offset={offset}
        />
      )}
    </div>
  );
}

function HistoryComponentComparison({ filters, report }: { filters: Filters; report: Report }) {
  const selected = [...filters.components].sort((a, b) =>
    historicalIdentity(a).localeCompare(historicalIdentity(b)),
  );
  const active = historicalIdentity(filters);
  const activeSummary =
    report.sameScope && !filters.codes.length && !filters.family ? report.data?.summary : undefined;
  const reports = useQueries({
    queries: selected.map((item) => {
      const request = historyRequest({
        ...item,
        calculation_id: filters.calculation,
        condition: filters.condition,
        site: filters.sites,
        include_options: 'false',
        limit: '1',
      });
      return {
        queryKey: ['historical-life', 'comparison', request],
        queryFn: ({ signal }: { signal: AbortSignal }) =>
          appApi<HistoricalLifePanel>('/analisis/vida-historica?' + request, { signal }),
        enabled:
          Boolean(filters.calculation) && !(activeSummary && historicalIdentity(item) === active),
        staleTime: Infinity,
        retry: false,
      };
    }),
  });
  return (
    <section className="history-component-comparison" aria-label="Comparación de componentes">
      <h2>Comparación de componentes</h2>
      <p>Todas las familias y códigos. Elige un componente para ver su detalle.</p>
      <ul>
        {selected.map((item, index) => {
          const id = historicalIdentity(item);
          const result = reports[index];
          const summary = (id === active && activeSummary) || result.data?.summary;
          return (
            <li key={id}>
              <button
                type="button"
                aria-pressed={id === active}
                onClick={() => {
                  if (id !== active)
                    writeHistoryComponents(
                      [
                        item,
                        ...filters.components.filter((entry) => historicalIdentity(entry) !== id),
                      ],
                      true,
                    );
                }}
              >
                <strong>{item.component}</strong>
                <small>{item.system || 'Sin sistema'}</small>
                {summary ? (
                  <>
                    <span>{historicalMedian(summary.median_km)}</span>
                    <small>
                      {summary.metric_kind === 'output_interval'
                        ? 'Intervalo entre salidas'
                        : 'Duración observada'}
                    </small>
                  </>
                ) : (
                  <small>{result.isError ? 'Historial no disponible' : 'Consultando…'}</small>
                )}
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function openHistoryGroup(item: HistoricalSummary, all = false) {
  updateHistoryQuery(
    {
      historyDetail: all ? 'all' : scopeKey(item),
      historyValid: item.valid_intervals ? 'valid' : 'excluded',
      historyOffset: null,
      historyInterval: null,
    },
    false,
    true,
  );
}

function GroupName({
  item,
  group,
  description,
}: {
  item: HistoricalSummary;
  group: HistoricalGrouping;
  description?: string;
}) {
  return (
    <span className="history-group-name">
      <strong>
        {group === 'code' ? description || item.code : item.family || 'Toda la flota'}
      </strong>
      <small>
        {description && `${item.code} · `}
        {labels[item.condition]}
        {group === 'family_code' && item.code ? ` · ${item.code}` : ''}
      </small>
    </span>
  );
}

function GroupMeasurements({ item, minimum }: { item: HistoricalSummary; minimum: number }) {
  return (
    <>
      <span className="history-group-median">
        <strong>{historicalMedian(item.median_km)}</strong>
        <small>
          {item.median_km == null ? `Mínimo ${minimum} intervalos válidos` : 'mediana observada'}
        </small>
      </span>
      <span className="history-group-sample">
        <strong>{number(item.valid_intervals)}</strong>
        <small>intervalos · {number(item.affected_vehicles)} buses</small>
      </span>
      <span className="history-group-reference">
        <small>Frecuencia vigente</small>
        <strong>{frequency(item)}</strong>
        {item.missing_references > 0 && <small>Referencia incompleta</small>}
      </span>
      <span className="history-group-tags">
        {item.excluded_intervals > 0 && (
          <span className="badge neutral">{number(item.excluded_intervals)} excluidos</span>
        )}
      </span>
    </>
  );
}

function HistoryGroup({
  item,
  group,
  description,
  minimum,
  busy,
}: {
  item: HistoricalSummary;
  group: HistoricalGrouping;
  description?: string;
  minimum: number;
  busy: boolean;
}) {
  const title = description?.trim();
  const codeDescription = title !== item.code ? title : undefined;
  return (
    <li>
      <button
        type="button"
        className="history-group-card"
        disabled={busy}
        aria-label={`Ver intervalos ${codeDescription || item.family || 'flota'} ${item.code || 'todos los códigos'} ${labels[item.condition]}`}
        onClick={(event) => {
          event.currentTarget.focus();
          if (!busy) openHistoryGroup(item);
        }}
      >
        <span className="history-group-icon">
          <History size={23} aria-hidden="true" />
        </span>
        <GroupName item={item} group={group} description={codeDescription} />
        <GroupMeasurements item={item} minimum={minimum} />
        <ChevronRight size={18} aria-hidden="true" />
      </button>
    </li>
  );
}

function HistoryGroups({
  data,
  group,
  busy,
  paging,
}: {
  data: HistoricalLifePanel;
  group: HistoricalGrouping;
  busy: boolean;
  paging: boolean;
}) {
  const results = useRef<HTMLDivElement>(null);
  return (
    <article className="history-results" ref={results}>
      <header className="history-result-bar">
        <div>
          <h2>Por {groupingNames[group]}</h2>
          <small>{number(data.total)} grupos</small>
        </div>
        <button
          className="button secondary"
          disabled={busy}
          onClick={() => openHistoryGroup(data.summary, true)}
        >
          Ver todos los intervalos
        </button>
      </header>
      <ul className="history-group-list" aria-label="Comparación de intervalos históricos">
        {data.items.map((item) => (
          <HistoryGroup
            key={scopeKey(item)}
            item={item}
            group={group}
            description={group === 'code' ? data.code_descriptions?.[item.code] : undefined}
            busy={busy}
            minimum={data.minimum_intervals}
          />
        ))}
      </ul>
      {!data.items.length && (
        <Empty title="No hay grupos para estos filtros">
          Prueba agrupar por familia para incluir eventos sin código único.
        </Empty>
      )}
      <FleetPager
        label="Páginas del histórico"
        total={data.total}
        offset={data.offset}
        limit={data.limit}
        busy={paging}
        onChange={(value) => {
          updateHistoryQuery({ offset: value ? String(value) : null });
          results.current?.scrollIntoView({ block: 'start' });
        }}
      />
    </article>
  );
}

function HistoryMethod({ data }: { data: HistoricalLifePanel }) {
  return (
    <>
      {data.summary.metric_kind === 'output_interval' && (
        <details className="history-method">
          <summary>Salidas por recorrido</summary>
          <QuantityRates summary={data.summary} minimum={data.minimum_intervals} />
        </details>
      )}
      <details className="history-method">
        <summary>Criterios del cálculo</summary>
        <div>
          <p>
            La mediana usa intervalos completos y válidos entre salidas ERP. No confirma una
            instalación física ni modifica la frecuencia vigente.
          </p>
          <p>
            Los códigos .R y .U se consideran reparados; los demás, nuevos. Si una salida reúne
            varios códigos, basta uno reparado para clasificar el conjunto como Reparado.
          </p>
          <p>
            Los conjuntos sin identificación individual quedan excluidos. Las cantidades se separan
            por unidad y no incluyen el último evento abierto.
          </p>
          <small>Historial hasta {date(data.cutoff_date)}</small>
        </div>
      </details>
    </>
  );
}

function HistoryNotes({ data, group }: { data: HistoricalLifePanel; group: HistoricalGrouping }) {
  const count = data.summary.unattributed_intervals;
  if (group === 'family' || !count) return null;
  return (
    <div className="notice">
      <span>
        Hubo días en que una misma salida de almacén registró dos o más códigos del mismo
        componente.{' '}
        {count === 1
          ? 'Ese intervalo solo aparece'
          : `Los ${number(count)} intervalos asociados a esas salidas solo aparecen`}{' '}
        en <strong>Por familia</strong> y {count === 1 ? 'queda' : 'quedan'} fuera de{' '}
        <strong>Por código</strong>.
      </span>
    </div>
  );
}

function HistoryResults({ filters, report }: { filters: Filters; report: Report }) {
  const data = report.data;
  if (!data || !report.sameScope)
    return report.isError ? null : <Empty title="Consultando historial…" />;
  if (data.selection_required)
    return <Empty title="Elige un componente para comenzar">Busca por nombre o sistema.</Empty>;
  const blocked = report.isPlaceholderData || report.isError;
  return (
    <div aria-busy={report.isFetching}>
      {report.isPlaceholderData && (
        <p className="history-note" role="status">
          Consultando selección…
        </p>
      )}
      <HistoricalHeadline data={data} />
      <HistoricalConditionComparison
        items={data.comparisons}
        condition={filters.condition}
        disabled={blocked}
      />
      <HistoryNotes data={data} group={filters.group} />
      <HistoryGroups data={data} group={filters.group} busy={blocked} paging={report.isFetching} />
      <HistoryMethod data={data} />
    </div>
  );
}

function HistoryIntervalDialog({ filters, report }: { filters: Filters; report: Report }) {
  const data = report.data;
  if (!data || report.isPlaceholderData || report.isError) return null;
  const detail = filters.params.get('historyDetail');
  const scope =
    detail === 'all' ? data.summary : data.items.find((item) => scopeKey(item) === detail);
  if (!scope) return null;
  return (
    <Intervals
      panel={data}
      scope={scope}
      params={filters.params}
      close={() => updateHistoryQuery(clearHistoryDetail, false)}
    />
  );
}

function HistoryReturn({ params }: { params: URLSearchParams }) {
  const destination = safePartsReturn(params.get('partsReturn'));
  return destination ? (
    <PartsLink className="text-button history-back" href={destination}>
      ← Volver a Estado de piezas
    </PartsLink>
  ) : null;
}

export default function FleetHistorical() {
  const location = useLocation();
  const filters = useMemo(() => historyLocation(location), [location]);
  const report = useHistoricalReport(filters);
  const failedSelection = report.isError && Boolean(filters.component || filters.system);
  const picker = usePickerFallback(filters, failedSelection);
  usePinReport(filters, report);
  const refreshState = useHistoryRefresh(filters, failedSelection);
  return (
    <section className="fleet-historical" aria-label={historicalLifeTitle}>
      <HistoryReturn params={filters.params} />
      <HistoryHeader
        calculation={filters.calculation}
        busy={report.isFetching}
        refreshState={refreshState}
      />
      <HistoryErrors report={report} picker={picker} refreshState={refreshState} />
      <HistoryControls
        filters={filters}
        report={report}
        picker={picker}
        refreshState={refreshState}
      />
      {filters.components.length > 1 && (
        <HistoryComponentComparison filters={filters} report={report} />
      )}
      <HistoryResults filters={filters} report={report} />
      <HistoryIntervalDialog filters={filters} report={report} />
    </section>
  );
}
