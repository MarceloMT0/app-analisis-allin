import { useEffect, useMemo } from 'react';
import { useQuery, type UseQueryResult } from '@tanstack/react-query';
import { RefreshCw, Upload, Warehouse } from 'lucide-react';
import { appApi, date, number } from './api';
import { useLocation, useQueryDraft } from './navigation';
import { canWrite } from './session';
import { type StockOptions, type StockPage, type StockTab, stockTab } from './stockData';
import { StockDetail } from './StockDetail';
import { StockFilters } from './StockFilters';
import { useStockOptions, useStockRefresh } from './StockPublication';
import {
  clearStockFilters,
  stockOffset,
  stockPeriod,
  stockRequest,
  stockSite,
  updateStock,
} from './StockQuery';
import { StockResults } from './StockResults';
import { stockSiteOptions } from './stockWarehouses';
import { Empty, ErrorBox } from './ui';
import './styles/stock.css';

const tabs = [
  ['coverage', 'Cobertura'],
  ['inventory', 'Existencias'],
  ['review', 'Por revisar'],
] as const;
const metrics = [
  ['products', 'Productos con demanda'],
  ['shortage', 'Con faltante'],
  ['covered', 'Cubiertos'],
  ['review', 'Por revisar'],
] as const;

function applySearch(value: string) {
  updateStock({ query: value }, true, true);
}

function visibleStockSites(
  warehouses: StockOptions['warehouses'] | undefined,
  mapping: StockOptions['warehouse_sites'],
  site: string,
) {
  const values = stockSiteOptions(warehouses || [], mapping);
  if (site && !values.some((option) => option.value === site)) {
    values.push({ value: site, label: site === '__none__' ? 'Sin sede asignada' : site });
  }
  return values;
}

function useStockLocation(params: URLSearchParams, location: string, options?: StockOptions) {
  const mapping = options?.warehouse_sites;
  const warehouses = options?.warehouses;
  const site = stockSite(params.get('warehouse'), params.get('site'), mapping);
  const siteOptions = useMemo(
    () => visibleStockSites(warehouses, mapping, site),
    [warehouses, mapping, site],
  );
  const oldLocation = params.has('warehouse') || params.has('sector');
  useEffect(() => {
    // Keep the visible old location and omit the old invisible sector restriction.
    if (options && oldLocation) updateStock({ site, warehouse: null, sector: null }, false, true);
  }, [location, options, oldLocation, site]);
  return { site, siteOptions };
}

function useStockRows(common: string, tab: StockTab, pageOffset: number, enabled: boolean) {
  const resource = tab === 'review' ? 'por-revisar' : 'productos';
  const list = useQuery({
    queryKey: ['stock-list', common, tab, pageOffset],
    queryFn: ({ signal }) =>
      appApi<StockPage>(`/stock/${resource}?${common}&view=${tab}&offset=${pageOffset}`, {
        signal,
      }),
    enabled,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  const summary = useQuery({
    queryKey: ['stock-summary', common],
    queryFn: ({ signal }) => appApi<Record<string, number>>('/stock/resumen?' + common, { signal }),
    enabled: enabled && tab === 'coverage',
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  return { list, summary };
}

function useStockWorkspace() {
  const location = useLocation();
  const params = new URL(location, window.location.origin).searchParams;
  const pinned = params.get('stockCalculation');
  const options = useStockOptions(pinned);
  const identity = pinned || options.data?.calculation_id || '';
  const { site, siteOptions } = useStockLocation(params, location, options.data);
  const tab = stockTab(params.get('stockTab'));
  const period = stockPeriod(params.get('horizon'));
  const query = params.get('query') || '';
  const [draft, setDraft] = useQueryDraft(query, applySearch);
  const common = stockRequest(identity, period, query, site, options.data?.warehouse_sites, params);
  const pageOffset = stockOffset(params.get('offset'));
  const enabled = Boolean(identity && options.data) && !options.isError && draft === query;
  const { list, summary } = useStockRows(common, tab, pageOffset, enabled);

  function clear() {
    setDraft('');
    clearStockFilters();
  }

  return {
    location,
    params,
    options,
    identity,
    site,
    siteOptions,
    tab,
    period,
    draft,
    setDraft,
    clear,
    common,
    pageOffset,
    enabled,
    list,
    summary,
  };
}

type StockWorkspace = ReturnType<typeof useStockWorkspace>;
type StockRefresh = ReturnType<typeof useStockRefresh>;

function RefreshStock({ status }: { status: StockRefresh }) {
  return (
    <button
      className="button secondary"
      disabled={status.refreshing}
      onClick={() => void status.refresh()}
    >
      <RefreshCw size={17} /> Actualizar datos
    </button>
  );
}

function StockHeading({ status }: { status: StockRefresh }) {
  return (
    <div className="page-heading">
      <div className="page-title-group">
        <span className="page-title-icon">
          <Warehouse size={26} />
        </span>
        <div>
          <h1>Stock y cobertura</h1>
          <p>Compara las existencias con los repuestos previstos.</p>
        </div>
      </div>
      <div className="stock-actions">
        <RefreshStock status={status} />
        {canWrite() && (
          <a className="button primary" href="/app/datos/importaciones?tipo=stock">
            <Upload size={17} /> Importar stock
          </a>
        )}
      </div>
    </div>
  );
}

function StockRefreshNotices({ status }: { status: StockRefresh }) {
  return (
    <>
      {status.hasUpdate && (
        <div className="notice" role="status">
          Hay una actualización disponible.{' '}
          <button
            className="link-button"
            disabled={status.refreshing}
            onClick={() => void status.refresh()}
          >
            Actualizar datos
          </button>
        </div>
      )}
      {status.refreshError && (
        <ErrorBox error={status.refreshError} retry={() => void status.refresh()} />
      )}
    </>
  );
}

function StockPreparationNotice({ options }: { options: UseQueryResult<StockOptions> }) {
  const data = options.data;
  if (!data?.error) return null;
  const job = data.job_id;
  const retry = async (jobId: string) => {
    await appApi('/stock/reintentar?' + new URLSearchParams({ job_id: jobId }), {
      method: 'POST',
    }).catch(() => undefined);
    await options.refetch();
  };
  return (
    <div className="notice error" role="alert">
      {data.error}
      {canWrite() && job && (
        <button className="button secondary" onClick={() => void retry(job)}>
          Reintentar preparación
        </button>
      )}
    </div>
  );
}

function StockMetadata({ options, scopeName }: { options: StockOptions; scopeName?: string }) {
  return (
    <>
      {options.different_dates && (
        <details className="stock-date-note">
          <summary>Stock y demanda de fechas distintas</summary>
          <p>
            Stock: {date(options.captured_at!)} · Demanda al {date(options.cutoff!)}. Comparación
            orientativa; no se reconstruyen movimientos entre fechas.
          </p>
        </details>
      )}
      {options.scope?.kind === 'partial' && (
        <div className="notice">
          Captura parcial: las posiciones se pueden consultar, pero no confirman el stock completo.
        </div>
      )}
      {scopeName && <p className="notice">Stock de {scopeName} · Demanda de toda la flota</p>}
    </>
  );
}

function StockTabs({ tab }: { tab: StockTab }) {
  return (
    <nav className="stock-tabs" aria-label="Consultas de stock">
      {tabs.map(([value, label]) => (
        <button
          key={value}
          className={tab === value ? 'active' : ''}
          aria-current={tab === value ? 'page' : undefined}
          onClick={() => updateStock({ stockTab: value }, true)}
        >
          {label}
        </button>
      ))}
    </nav>
  );
}

function StockSummary({ summary }: { summary: UseQueryResult<Record<string, number>> }) {
  if (summary.isError)
    return <ErrorBox error={summary.error} retry={() => void summary.refetch()} />;
  return (
    <div className="stock-kpis">
      {metrics.map(([key, label]) => (
        <div key={key}>
          <span>{label}</span>
          <strong>{summary.data ? number(summary.data[key]) : '…'}</strong>
        </div>
      ))}
    </div>
  );
}

function CurrentStockDetail({
  state,
  metadata,
}: {
  state: StockWorkspace;
  metadata: StockOptions;
}) {
  const { params, identity, common, list } = state;
  const code = params.get('stockProduct');
  if (!code) return null;
  const unit = params.get('stockUnit') || '';
  const index = list.data?.items.findIndex((row) => row.code === code && row.unit === unit) ?? 0;
  return (
    <StockDetail
      key={`${identity}:${code}:${unit}`}
      common={common}
      code={code}
      unit={unit}
      metadata={metadata}
      returnFocusId={`stock-row-${index}`}
    />
  );
}

function PublishedStock({ state, metadata }: { state: StockWorkspace; metadata: StockOptions }) {
  const {
    tab,
    params,
    site,
    siteOptions,
    period,
    draft,
    setDraft,
    clear,
    summary,
    list,
    enabled,
    location,
    pageOffset,
  } = state;
  return (
    <>
      <StockMetadata
        options={metadata}
        scopeName={siteOptions.find((option) => option.value === site)?.label}
      />
      <StockTabs tab={tab} />
      <StockFilters
        params={params}
        tab={tab}
        components={metadata.components}
        siteOptions={siteOptions}
        site={site}
        period={period}
        draft={draft}
        onSearch={setDraft}
        onChange={(values) => updateStock(values, true)}
        onClear={clear}
      />
      {tab === 'coverage' && <StockSummary summary={summary} />}
      <div className="stock-section">
        <StockResults
          list={list}
          enabled={enabled}
          tab={tab}
          metadata={metadata}
          location={location}
          offset={pageOffset}
          onOpen={(row) => updateStock({ stockProduct: row.code, stockUnit: row.unit })}
          onPage={(value) => updateStock({ offset: String(value) })}
        />
      </div>
      <CurrentStockDetail state={state} metadata={metadata} />
    </>
  );
}

function StockContent({ state }: { state: StockWorkspace }) {
  const { options, identity } = state;
  if (options.isError)
    return (
      <>
        <ErrorBox error={options.error} retry={() => void options.refetch()} />
        <button
          className="button secondary"
          onClick={() => updateStock({ stockCalculation: null }, true)}
        >
          Abrir versión actual
        </button>
      </>
    );
  if (options.isPending) return <Empty title="Consultando stock…" />;
  if (!identity)
    return (
      <Empty
        title={
          options.data.status === 'no_stock'
            ? 'Todavía no hay stock importado'
            : 'Preparando cobertura'
        }
      >
        {options.data.error ||
          'Carga una captura de stock para consultar existencias y cobertura. La demanda publicada se conserva.'}
      </Empty>
    );
  return <PublishedStock state={state} metadata={options.data} />;
}

export default function Stock() {
  const state = useStockWorkspace();
  const status = useStockRefresh(state.identity);
  return (
    <section className="stock-workspace">
      <StockHeading status={status} />
      <StockRefreshNotices status={status} />
      <StockPreparationNotice options={state.options} />
      <StockContent state={state} />
    </section>
  );
}
