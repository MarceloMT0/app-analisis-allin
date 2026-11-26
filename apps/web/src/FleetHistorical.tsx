import { useEffect, useMemo, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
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
import { HistoricalPicker } from './HistoricalPicker';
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
  return {
    params,
    calculation: params.get('historyCalculation') || '',
    component: params.get('component') || '',
    system: params.get('system') || '',
    family: params.get('family') || '',
    code: params.get('code') || '',
    sites: params.getAll('site'),
    condition: historicalCondition(params.get('condition')),
    group: historicalGrouping(params.get('groupBy')),
    offset: fleetOffset(params.get('offset')),
  };
}

type Filters = ReturnType<typeof historyLocation>;

function makeReportRequest(filters: Filters, calculation: string, offset: number, reset = false) {
  const { component, system, family, code, condition } = filters;
  return historyRequest({
    calculation_id: calculation,
    ...(reset ? emptySelection : { component, system, family, code, condition }),
    site: filters.sites,
    group_by: filters.group,
    offset: String(offset),
    limit: '25',
  });
}

function useHistoricalReport(filters: Filters) {
  const request = makeReportRequest(filters, filters.calculation, filters.offset);
  return useQuery({
    queryKey: ['historical-life', 'fleet', request],
    queryFn: ({ signal }) =>
      appApi<HistoricalLifePanel>('/analisis/vida-historica?' + request, { signal }),
    placeholderData: (previous, previousQuery) =>
      sameReadScope(previousQuery?.queryKey.at(-1), request) ? previous : undefined,
    staleTime: Infinity,
    retry: false,
  });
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
    client.setQueryData(['historical-life', 'fleet', request], data, { updatedAt });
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
      client.setQueryData(['historical-life', 'fleet', pinned], next);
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

function chooseHistoryComponent(
  item: { component: string; system: string },
  refreshState: RefreshState,
) {
  refreshState.setRefreshError(null);
  updateHistoryQuery(
    { component: item.component, system: item.system, family: null, code: null, condition: null },
    true,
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
  const { component, system, calculation, sites, family, code, condition, group, offset } = filters;
  return (
    <div className="history-controls-panel">
      <HistoricalPicker
        value={{ component, system }}
        options={options}
        disabled={refreshState.refreshing || !options.length}
        onChange={(item) => chooseHistoryComponent(item, refreshState)}
      />
      {data && !data.selection_required && (
        <FleetHistoricalFilters
          data={data}
          calculation={calculation}
          sites={sites}
          family={family}
          code={code}
          condition={condition}
          group={group}
          offset={offset}
        />
      )}
    </div>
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

function GroupName({ item, group }: { item: HistoricalSummary; group: HistoricalGrouping }) {
  return (
    <span className="history-group-name">
      <strong>{group === 'code' ? item.code : item.family || 'Toda la flota'}</strong>
      <small>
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
  minimum,
  busy,
}: {
  item: HistoricalSummary;
  group: HistoricalGrouping;
  minimum: number;
  busy: boolean;
}) {
  return (
    <li>
      <button
        type="button"
        className="history-group-card"
        disabled={busy}
        aria-label={`Ver intervalos ${item.family || 'flota'} ${item.code || 'todos los códigos'} ${labels[item.condition]}`}
        onClick={(event) => {
          event.currentTarget.focus();
          if (!busy) openHistoryGroup(item);
        }}
      >
        <span className="history-group-icon">
          <History size={23} aria-hidden="true" />
        </span>
        <GroupName item={item} group={group} />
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
  return (
    <>
      {data.summary.metric_kind === 'output_interval' && (
        <p className="history-note">
          En líquidos, el intervalo incluye cambios y rellenos; no mide su duración ni el consumo
          real.
        </p>
      )}
      {group !== 'family' && data.summary.unattributed_intervals > 0 && (
        <div className="notice">
          {number(data.summary.unattributed_intervals)} intervalos con varios códigos solo pueden
          consultarse por familia, sin atribuirlos a un código.
        </div>
      )}
    </>
  );
}

function HistoryResults({ filters, report }: { filters: Filters; report: Report }) {
  const data = report.data;
  if (!data) return report.isError ? null : <Empty title="Consultando historial…" />;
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
      <HistoryResults filters={filters} report={report} />
      <HistoryIntervalDialog filters={filters} report={report} />
    </section>
  );
}
