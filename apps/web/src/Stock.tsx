import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ChevronRight, RefreshCw, Upload, Warehouse } from 'lucide-react';
import { appApi, date, number } from './api';
import { navigate, useLocation, useViewActive } from './navigation';
import { canWrite } from './session';
import { ErrorBox, Empty, Modal } from './ui';
import { MultiSelectFilter } from './MultiSelectFilter';
import { InterventionPicker } from './InterventionPicker';
import { searchHint } from './textSearch';
import { stockSiteLabel, stockSiteOptions } from './stockWarehouses';
import './styles/stock.css';

type Row = {
  code: string;
  unit: string;
  description: string;
  component?: string;
  system?: string;
  stock?: string | null;
  prepare?: string;
  shortage?: string | null;
  remaining?: string | null;
  state?: string;
  partial?: boolean;
  issues?: string[];
  condition?: string;
  active?: boolean;
  has_demand?: boolean;
  warehouses?: string[];
  recent_movement?: boolean | null;
  reason?: string;
  row_number?: number;
  warehouse?: string;
  sector?: string;
  quantity?: string;
  source_unit?: string;
  source_code?: string;
  padron?: string;
  family?: string;
  maintenance?: string;
  preventive_quantity?: string;
  additional_quantity?: string | null;
  total_quantity?: string;
  origin?: string;
  compatible_buses?: string[];
  shortage_cost?: string | null;
};
type Options = {
  calculation_id: string | null;
  latest_calculation_id: string | null;
  status: string;
  error?: string;
  job_id?: string;
  captured_at?: string;
  cutoff?: string;
  different_dates?: boolean;
  preventive_calculation_id?: string;
  history_available?: boolean;
  scope?: { kind: string; warehouse?: string };
  sites?: { value: string; label: string }[];
  warehouse_sites?: Record<string, string[]>;
  warehouses: string[];
  sectors: Record<string, string[]>;
  components: [string, string][];
  families: string[];
};
type Page = { items: Row[]; total: number; offset: number; limit: number };
const labels: Record<string, string> = {
  shortage: 'Con faltante',
  covered: 'Cubierto',
  review: 'Por revisar',
  unknown: 'Sin dato de stock',
};
const reasons: Record<string, string> = {
  duplicate: 'Posición ambigua',
  negative: 'Cantidad negativa',
  unit: 'Unidad por resolver',
  quantity: 'Cantidad inválida',
  unresolved: 'Necesidad sin resolver',
  partial: 'Demanda parcial',
};
const numeric = (value: string | null | undefined) =>
  value == null ? 'Sin dato' : number(Number(value));
const offset = (value: string | null) =>
  value && /^\d+$/.test(value) && Number.isSafeInteger(Number(value)) ? Number(value) : 0;
const optionsKey = (calculation: string | null) => ['stock-options', calculation];

function update(values: Record<string, string | string[] | null>, reset = false, replace = false) {
  const url = new URL(window.location.href);
  if (reset)
    for (const key of [
      'offset',
      'stockProduct',
      'stockUnit',
      'needsOffset',
      'positionsOffset',
      'alternativesOffset',
      'stockPadron',
      'stockFamily',
    ])
      url.searchParams.delete(key);
  for (const [key, value] of Object.entries(values)) {
    url.searchParams.delete(key);
    if (Array.isArray(value)) value.forEach((v) => url.searchParams.append(key, v));
    else if (value !== null && value !== '') url.searchParams.set(key, value);
  }
  navigate(url.pathname + url.search, false, replace);
}

function Pager({
  total,
  at,
  size,
  busy,
  onChange,
}: {
  total: number;
  at: number;
  size: number;
  busy: boolean;
  onChange: (value: number) => void;
}) {
  return (
    <div className="stock-pager">
      <span>{total ? `${at + 1}–${Math.min(at + size, total)} de ${total}` : '0 resultados'}</span>
      <div>
        <button
          className="button secondary"
          disabled={busy || at === 0}
          onClick={() => onChange(Math.max(0, at - size))}
        >
          Anterior
        </button>
        <button
          className="button secondary"
          disabled={busy || at + size >= total}
          onClick={() => onChange(at + size)}
        >
          Siguiente
        </button>
      </div>
    </div>
  );
}

export default function Stock() {
  const location = useLocation(),
    params = new URL(location, window.location.origin).searchParams;
  const client = useQueryClient();
  const active = useViewActive();
  const pinned = params.get('stockCalculation');
  const tab = ['coverage', 'inventory', 'review'].includes(params.get('stockTab') || '')
    ? params.get('stockTab')!
    : 'coverage';
  const period = ['30', '60', '90'].includes(params.get('horizon') || '')
    ? params.get('horizon')!
    : '90';
  const query = params.get('query') || '',
    [draft, setDraft] = useState(query);
  const [search, setSearch] = useState(query);
  useEffect(() => setDraft(query), [query]);
  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(draft);
      if (draft !== query) update({ query: draft }, true, true);
    }, 250);
    return () => clearTimeout(timer);
  }, [draft, query]);
  const options = useQuery({
    queryKey: optionsKey(pinned),
    queryFn: ({ signal }) =>
      appApi<Options>(
        '/stock/opciones' + (pinned ? '?' + new URLSearchParams({ calculation_id: pinned }) : ''),
        { signal },
      ),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false,
  });
  useEffect(() => {
    if (!pinned && options.data?.calculation_id) {
      client.setQueryData(optionsKey(options.data.calculation_id), options.data, {
        updatedAt: options.dataUpdatedAt,
      });
      update({ stockCalculation: options.data.calculation_id }, false, true);
    }
  }, [pinned, options.data, options.dataUpdatedAt, client]);
  const identity = pinned || options.data?.calculation_id || '';
  const warehouse = params.get('warehouse');
  const mapping = options.data?.warehouse_sites;
  const singleSite = warehouse
    ? Object.entries(mapping || {}).find(
        ([, codes]) => codes.length === 1 && codes[0] === warehouse,
      )?.[0]
    : undefined;
  const site = singleSite || warehouse || params.get('site') || '';
  const siteOptions = stockSiteOptions(options.data?.warehouses || [], mapping);
  if (site && !siteOptions.some((option) => option.value === site))
    siteOptions.push({ value: site, label: site === '__none__' ? 'Sin sede asignada' : site });
  // Adapt older location links without retaining an invisible sector restriction.
  useEffect(() => {
    if (options.data && (params.has('warehouse') || params.has('sector')))
      update({ site, warehouse: null, sector: null }, false, true);
  }, [location, options.data, site]);
  const requestParams = new URLSearchParams({
    calculation_id: identity,
    horizon: period,
    query: search,
  });
  for (const key of ['component_scope', 'condition', 'demand', 'no_recent', 'reason', 'sort'])
    if (params.has(key)) requestParams.set(key, params.get(key)!);
  if (site) requestParams.set(mapping?.[site] || site === '__none__' ? 'site' : 'warehouse', site);
  params
    .getAll('state')
    .filter((s) => s in labels)
    .forEach((s) => requestParams.append('state', s));
  const common = requestParams.toString(),
    pageOffset = offset(params.get('offset'));
  const enabled =
    Boolean(identity && options.data) && !options.isError && search === query && draft === query;
  const list = useQuery({
    queryKey: ['stock-list', common, tab, pageOffset],
    queryFn: ({ signal }) =>
      appApi<Page>(
        `/stock/${tab === 'review' ? 'por-revisar' : 'productos'}?${common}&view=${tab}&offset=${pageOffset}`,
        { signal },
      ),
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
  const [newVersion, setNewVersion] = useState<string | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    const check = async () => {
      const value = await appApi<Options>('/stock/opciones', { signal: controller.signal }).catch(
        () => null,
      );
      if (value && !controller.signal.aborted) setNewVersion(value.latest_calculation_id);
    };
    const timer = setInterval(() => void check(), 30000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [identity]);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshError, setRefreshError] = useState<Error | null>(null);
  async function refresh() {
    setRefreshing(true);
    setRefreshError(null);
    try {
      const result = await appApi<Options>('/stock/opciones');
      if (!active.current) return;
      client.setQueryData(optionsKey(null), result);
      if (result.calculation_id) {
        client.setQueryData(optionsKey(result.calculation_id), result);
        update({ stockCalculation: result.calculation_id }, true);
      }
      setNewVersion(null);
    } catch (error) {
      setRefreshError(error as Error);
    } finally {
      setRefreshing(false);
    }
  }
  const clear = () => {
    setDraft('');
    setSearch('');
    update(
      {
        ...Object.fromEntries(
          [
            'query',
            'component_scope',
            'site',
            'warehouse',
            'sector',
            'state',
            'condition',
            'demand',
            'no_recent',
            'reason',
            'sort',
          ].map((k) => [k, null]),
        ),
        horizon: '90',
      },
      true,
    );
  };
  return (
    <section className="stock-workspace">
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
          <button className="button secondary" disabled={refreshing} onClick={() => void refresh()}>
            <RefreshCw size={17} /> Actualizar datos
          </button>
          {canWrite() && (
            <a className="button primary" href="/app/datos/importaciones?tipo=stock">
              <Upload size={17} /> Importar stock
            </a>
          )}
        </div>
      </div>
      {newVersion && newVersion !== identity && (
        <div className="notice" role="status">
          Hay una actualización disponible.{' '}
          <button className="link-button" disabled={refreshing} onClick={() => void refresh()}>
            Actualizar datos
          </button>
        </div>
      )}
      {refreshError && <ErrorBox error={refreshError} retry={() => void refresh()} />}
      {options.data?.error && (
        <div className="notice error" role="alert">
          {options.data.error}
          {canWrite() && options.data.job_id && (
            <button
              className="button secondary"
              onClick={() =>
                void appApi(
                  '/stock/reintentar?' + new URLSearchParams({ job_id: options.data!.job_id! }),
                  { method: 'POST' },
                )
                  .then(() => options.refetch())
                  .catch(() => options.refetch())
              }
            >
              Reintentar preparación
            </button>
          )}
        </div>
      )}
      {options.isError ? (
        <>
          <ErrorBox error={options.error} retry={() => void options.refetch()} />
          <button
            className="button secondary"
            onClick={() => update({ stockCalculation: null }, true)}
          >
            Abrir versión actual
          </button>
        </>
      ) : options.isPending ? (
        <Empty title="Consultando stock…" />
      ) : !identity ? (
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
      ) : (
        <>
          {options.data.different_dates && (
            <details className="stock-date-note">
              <summary>Stock y demanda de fechas distintas</summary>
              <p>
                Stock: {date(options.data.captured_at!)} · Demanda al {date(options.data.cutoff!)}.
                Comparación orientativa; no se reconstruyen movimientos entre fechas.
              </p>
            </details>
          )}
          {options.data.scope?.kind === 'partial' && (
            <div className="notice">
              Captura parcial: las posiciones se pueden consultar, pero no confirman el stock
              completo.
            </div>
          )}
          {site && (
            <p className="notice">
              Stock de {siteOptions.find((option) => option.value === site)?.label} · Demanda de
              toda la flota
            </p>
          )}
          <nav className="stock-tabs" aria-label="Consultas de stock">
            {[
              ['coverage', 'Cobertura'],
              ['inventory', 'Existencias'],
              ['review', 'Por revisar'],
            ].map(([value, label]) => (
              <button
                key={value}
                className={tab === value ? 'active' : ''}
                aria-current={tab === value ? 'page' : undefined}
                onClick={() => update({ stockTab: value }, true)}
              >
                {label}
              </button>
            ))}
          </nav>
          <div className="stock-section">
            <div className="stock-filters">
              <label className="stock-search">
                Buscar producto, código o componente
                <input
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  placeholder="Descripción o código…"
                  title={searchHint}
                />
              </label>
              <InterventionPicker
                label="Componente controlado"
                value={params.get('component_scope') || ''}
                options={[
                  { value: '', label: 'Todos los componentes' },
                  ...options.data.components.map(([c, s]) => ({
                    value: JSON.stringify([c, s]),
                    label: c,
                    detail: s || 'Sin sistema',
                  })),
                ]}
                onChange={(v) => update({ component_scope: v }, true)}
              />
              <InterventionPicker
                label="Sede"
                value={site}
                options={[{ value: '', label: 'Todas' }, ...siteOptions]}
                onChange={(v) => update({ site: v, warehouse: null, sector: null }, true)}
              />
              <label>
                Horizonte
                <select value={period} onChange={(e) => update({ horizon: e.target.value }, true)}>
                  {[30, 60, 90].map((v) => (
                    <option key={v} value={v}>
                      {v} días
                    </option>
                  ))}
                </select>
              </label>
              {tab === 'coverage' && (
                <MultiSelectFilter
                  label="Estado"
                  emptyLabel="Todos"
                  options={Object.entries(labels).map(([value, label]) => ({ value, label }))}
                  selected={params.getAll('state')}
                  onChange={(v) => update({ state: v }, true)}
                />
              )}
              {tab === 'inventory' && (
                <>
                  <label>
                    Condición
                    <select
                      value={params.get('condition') || ''}
                      onChange={(e) => update({ condition: e.target.value }, true)}
                    >
                      {['', 'Nuevo', 'Reparado', 'Usado', 'Otra'].map((v) => (
                        <option key={v} value={v}>
                          {v || 'Todas'}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Demanda
                    <select
                      value={params.get('demand') || ''}
                      onChange={(e) => update({ demand: e.target.value }, true)}
                    >
                      <option value="">Todas</option>
                      <option value="yes">Con demanda prevista</option>
                      <option value="no">Sin demanda prevista</option>
                    </select>
                  </label>
                  <label className="stock-check">
                    <input
                      type="checkbox"
                      checked={params.get('no_recent') === 'true'}
                      onChange={(e) =>
                        update({ no_recent: e.target.checked ? 'true' : null }, true)
                      }
                    />{' '}
                    Sin salidas en 90 días
                  </label>
                </>
              )}
              {tab === 'review' && (
                <label>
                  Motivo
                  <select
                    value={params.get('reason') || ''}
                    onChange={(e) => update({ reason: e.target.value }, true)}
                  >
                    <option value="">Todos</option>
                    {Object.entries(reasons).map(([v, label]) => (
                      <option key={v} value={v}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <label>
                Ordenar
                <select
                  value={params.get('sort') || 'priority'}
                  onChange={(e) => update({ sort: e.target.value }, true)}
                >
                  <option value="priority">Prioridad</option>
                  <option value="description">Descripción</option>
                  <option value="code">Código</option>
                </select>
              </label>
              <button className="link-button" onClick={clear}>
                Limpiar
              </button>
            </div>
          </div>
          {tab === 'coverage' &&
            (summary.isError ? (
              <ErrorBox error={summary.error} retry={() => void summary.refetch()} />
            ) : (
              <div className="stock-kpis">
                {[
                  ['products', 'Productos con demanda'],
                  ['shortage', 'Con faltante'],
                  ['covered', 'Cubiertos'],
                  ['review', 'Por revisar'],
                ].map(([key, label]) => (
                  <div key={key}>
                    <span>{label}</span>
                    <strong>{summary.data ? number(summary.data[key]) : '…'}</strong>
                  </div>
                ))}
              </div>
            ))}
          <div className="stock-section">
            {list.isError ? (
              <ErrorBox error={list.error} retry={() => void list.refetch()} />
            ) : !enabled || list.isPending ? (
              <Empty title="Consultando resultados…" />
            ) : !list.data.items.length ? (
              <Empty title="Sin coincidencias">Prueba otros filtros.</Empty>
            ) : (
              <>
                <div className="table-scroll stock-table">
                  <table>
                    <thead>
                      <tr>
                        <th>Producto</th>
                        {tab === 'coverage' ? (
                          <>
                            <th>Previsto</th>
                            <th>Stock observado</th>
                            <th>Saldo</th>
                            <th>Estado</th>
                          </>
                        ) : tab === 'inventory' ? (
                          <>
                            <th>Condición</th>
                            <th>Stock observado</th>
                            <th>Sede</th>
                            <th>Demanda / movimientos</th>
                          </>
                        ) : (
                          <th>Motivo</th>
                        )}
                        <th>
                          <span className="sr-only">Abrir detalle</span>
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {list.data.items.map((row, i) => (
                        <tr
                          key={`${row.code}-${row.unit}-${i}`}
                          className={row.code ? 'stock-clickable' : ''}
                          onClick={() =>
                            row.code && update({ stockProduct: row.code, stockUnit: row.unit })
                          }
                        >
                          <td>
                            <button
                              id={`stock-row-${i}`}
                              className="stock-product-button"
                              disabled={!row.code}
                              onClick={(e) => {
                                e.stopPropagation();
                                update({ stockProduct: row.code, stockUnit: row.unit });
                              }}
                              aria-label={`Abrir ${row.description || row.component || row.code}`}
                            >
                              <strong>
                                {row.description ||
                                  row.component ||
                                  row.code ||
                                  'Necesidad sin código'}
                              </strong>
                              <small>{row.code}</small>
                              <small>{row.component}</small>
                            </button>
                          </td>
                          {tab === 'coverage' ? (
                            <>
                              <td>
                                {numeric(row.prepare)} {row.unit}
                                {row.partial && <small>Demanda parcial</small>}
                              </td>
                              <td>
                                {numeric(row.stock)} {row.stock != null ? row.unit : ''}
                              </td>
                              <td className={Number(row.shortage) > 0 ? 'stock-shortage' : ''}>
                                {row.shortage != null
                                  ? Number(row.shortage) > 0
                                    ? `${numeric(row.shortage)} ${row.unit} ${row.partial ? 'mínimo conocido' : 'de faltante'}`
                                    : `${numeric(row.remaining)} ${row.unit} de remanente`
                                  : 'Por determinar'}
                              </td>
                              <td>
                                <span className={`stock-state ${row.state}`}>
                                  {labels[row.state || 'review']}
                                </span>
                              </td>
                            </>
                          ) : tab === 'inventory' ? (
                            <>
                              <td>
                                {row.condition}
                                {row.active === false && (
                                  <small>Inactivo o sin clasificación</small>
                                )}
                              </td>
                              <td>
                                {numeric(row.stock)} {row.stock != null ? row.unit : ''}
                                {!!row.issues?.length && <small>Por revisar</small>}
                              </td>
                              <td>
                                {row.warehouses
                                  ?.map((code) => stockSiteLabel(code, mapping))
                                  .join(', ') || 'Sin sede'}
                              </td>
                              <td>
                                {row.has_demand ? 'Con demanda prevista' : 'Sin demanda prevista'}
                                <small>
                                  {row.recent_movement == null
                                    ? 'Sin información de movimientos'
                                    : row.recent_movement
                                      ? 'Con salidas recientes'
                                      : 'Sin salidas en 90 días'}
                                </small>
                              </td>
                            </>
                          ) : (
                            <td onClick={(e) => e.stopPropagation()}>
                              {row.reason}
                              {row.row_number && (
                                <small>
                                  Fila {row.row_number} ·{' '}
                                  {stockSiteLabel(row.warehouse || '', mapping)}
                                </small>
                              )}
                              {row.padron && <small>Padrón {row.padron}</small>}
                              {row.padron && (
                                <a
                                  className="link-button"
                                  href={`/app/flota/vehiculos/${encodeURIComponent(row.padron)}?${new URLSearchParams({ stockReturn: location, vehicleCalculation: options.data.preventive_calculation_id || '' })}`}
                                >
                                  Abrir bus
                                </a>
                              )}
                              {row.code && (
                                <a
                                  className="link-button"
                                  href={`/app/catalogo/codigos/${encodeURIComponent(row.code)}?${new URLSearchParams({ stockReturn: location })}`}
                                >
                                  Revisar código
                                </a>
                              )}
                            </td>
                          )}
                          <td>
                            <ChevronRight size={17} aria-hidden="true" />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <Pager
                  total={list.data.total}
                  at={pageOffset}
                  size={tab === 'review' ? 25 : 50}
                  busy={list.isFetching}
                  onChange={(v) => update({ offset: String(v) })}
                />
              </>
            )}
          </div>
          {params.get('stockProduct') && (
            <StockDetail
              key={`${identity}:${params.get('stockProduct')}:${params.get('stockUnit')}`}
              common={common}
              code={params.get('stockProduct')!}
              unit={params.get('stockUnit') || ''}
              metadata={options.data}
              returnFocusId={`stock-row-${list.data?.items.findIndex((r) => r.code === params.get('stockProduct') && r.unit === (params.get('stockUnit') || '')) ?? 0}`}
            />
          )}
        </>
      )}
    </section>
  );
}

function StockDetail({
  common,
  code,
  unit,
  metadata,
  returnFocusId,
}: {
  common: string;
  code: string;
  unit: string;
  metadata: Options;
  returnFocusId: string;
}) {
  const location = useLocation(),
    params = new URL(location, window.location.origin).searchParams;
  const selected = new URLSearchParams(common);
  selected.set('code', code);
  selected.set('unit', unit);
  const key = selected.toString();
  const part = ['needs', 'positions', 'alternatives'].includes(params.get('stockDetailTab') || '')
    ? params.get('stockDetailTab')!
    : 'needs';
  const setPart = (value: string) => update({ stockDetailTab: value });
  const [padron, setPadron] = useState(params.get('stockPadron') || ''),
    [search, setSearch] = useState(padron);
  const appliedPadron = params.get('stockPadron') || '';
  useEffect(() => setPadron(appliedPadron), [appliedPadron]);
  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(padron);
      if (padron !== appliedPadron) update({ stockPadron: padron, needsOffset: null }, false, true);
    }, 250);
    return () => clearTimeout(timer);
  }, [padron, appliedPadron]);
  const detail = useQuery({
    queryKey: ['stock-detail', key],
    queryFn: ({ signal }) => appApi<{ item: Row }>('/stock/detalle?' + key, { signal }),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  const detailPage = offset(
    params.get(
      part === 'needs'
        ? 'needsOffset'
        : part === 'positions'
          ? 'positionsOffset'
          : 'alternativesOffset',
    ),
  );
  const local = new URLSearchParams(selected);
  local.set('offset', String(detailPage));
  if (part === 'needs') {
    local.set('query_padron', search);
    params.getAll('stockFamily').forEach((family) => local.append('family', family));
  }
  const endpoint =
    part === 'needs' ? 'necesidades' : part === 'positions' ? 'posiciones' : 'alternativas';
  const rows = useQuery({
    queryKey: ['stock-detail-page', endpoint, local.toString()],
    queryFn: ({ signal }) => appApi<Page>(`/stock/detalle/${endpoint}?${local}`, { signal }),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  const origin = new URLSearchParams({ stockReturn: location });
  const row = detail.data?.item;
  return (
    <Modal
      open
      wide
      returnFocusId={returnFocusId}
      closeOnOutside
      title={row?.description || code}
      description={`${code} · ${row?.component || ''}${row?.system ? ' · ' + row.system : ''}`}
      onClose={() =>
        update({
          stockProduct: null,
          stockUnit: null,
          needsOffset: null,
          positionsOffset: null,
          alternativesOffset: null,
        })
      }
    >
      <div className="stock-detail">
        {detail.isError ? (
          <ErrorBox error={detail.error} retry={() => void detail.refetch()} />
        ) : detail.isPending ? (
          <Empty title="Consultando producto…" />
        ) : (
          <>
            <div className="stock-detail-figures">
              <div>
                <span>Previsto</span>
                <strong>
                  {numeric(row?.prepare)} <small>{row?.unit}</small>
                </strong>
                {row?.partial && <small>Demanda parcial</small>}
              </div>
              <div>
                <span>Stock observado</span>
                <strong>
                  {numeric(row?.stock)} <small>{row?.stock != null ? row?.unit : ''}</small>
                </strong>
              </div>
              <div>
                <span>
                  {Number(row?.shortage) > 0 ? 'Faltante' : 'Remanente respecto al horizonte'}
                </span>
                <strong className={Number(row?.shortage) > 0 ? 'stock-shortage' : ''}>
                  {numeric(Number(row?.shortage) > 0 ? row?.shortage : row?.remaining)}{' '}
                  <small>{row?.unit}</small>
                </strong>
              </div>
            </div>
            {row?.shortage_cost != null && (
              <p>
                Costo referencial conocido del faltante:{' '}
                {new Intl.NumberFormat('es-PE', { style: 'currency', currency: 'PEN' }).format(
                  Number(row.shortage_cost),
                )}
              </p>
            )}
            {!!row?.issues?.length && (
              <p className="notice">{row.issues.map((s) => reasons[s] || s).join(' · ')}</p>
            )}
          </>
        )}
        <nav className="stock-tabs" aria-label="Detalle de stock">
          {[
            ['needs', 'Necesidades previstas'],
            ['positions', 'Existencias por sede'],
            ['alternatives', 'Alternativas compatibles'],
          ].map(([value, label]) => (
            <button
              key={value}
              className={part === value ? 'active' : ''}
              onClick={() => setPart(value)}
            >
              {label}
            </button>
          ))}
        </nav>
        {part === 'needs' && (
          <div className="stock-detail-filters">
            <label>
              Buscar padrón
              <input
                value={padron}
                onChange={(e) => setPadron(e.target.value)}
                placeholder="Padrón…"
                title={searchHint}
              />
            </label>
            <MultiSelectFilter
              label="Familia"
              emptyLabel="Todas"
              options={(metadata.families || []).map((family) => ({
                value: family,
                label: family,
              }))}
              selected={params.getAll('stockFamily')}
              onChange={(values) => update({ stockFamily: values, needsOffset: null })}
            />
            <small>El saldo superior corresponde a toda la demanda.</small>
          </div>
        )}
        {part === 'alternatives' && (
          <p className="stock-muted">
            Disponibilidad compartida. Estas alternativas no se asignan ni descuentan del faltante.
          </p>
        )}
        {rows.isError ? (
          <ErrorBox error={rows.error} retry={() => void rows.refetch()} />
        ) : rows.isPending ? (
          <Empty title="Consultando detalle…" />
        ) : (
          <>
            <div className="stock-detail-rows">
              {rows.data.items.length ? (
                rows.data.items.map((r, i) => (
                  <div className="stock-detail-row" key={i}>
                    {part === 'needs' ? (
                      <>
                        <div>
                          <a
                            href={`/app/flota/vehiculos/${encodeURIComponent(r.padron || '')}?${origin}&vehicleCalculation=${metadata.preventive_calculation_id}`}
                          >
                            <strong>Padrón {r.padron}</strong>
                          </a>
                          <small>
                            {r.family} · {r.maintenance || 'Histórico adicional'}
                          </small>
                          <small>
                            MP: {numeric(r.preventive_quantity)} · Adicional:{' '}
                            {numeric(r.additional_quantity)} {r.unit}
                          </small>
                        </div>
                        <div>
                          <strong>
                            {numeric(r.total_quantity)} {r.unit}
                          </strong>
                          <small>
                            {r.origin === 'padron'
                              ? 'Historial del padrón'
                              : r.origin === 'flota'
                                ? 'Historial de la flota'
                                : r.origin}
                          </small>
                        </div>
                      </>
                    ) : part === 'positions' ? (
                      <>
                        <div>
                          <strong>
                            {stockSiteLabel(r.warehouse || '', metadata.warehouse_sites) ||
                              'Sin sede'}
                          </strong>
                          <small>Fila {r.row_number}</small>
                          {r.source_code && r.source_code !== code && (
                            <small>Producto en origen: {r.source_code}</small>
                          )}
                          <small>{r.issues?.map((s) => reasons[s] || s).join(' · ')}</small>
                        </div>
                        <strong>
                          {numeric(r.quantity)} {r.source_unit}
                        </strong>
                      </>
                    ) : (
                      <>
                        <div>
                          <strong>{r.description}</strong>
                          <small>
                            {r.code} · {r.condition}
                          </small>
                          <small>Compatible con padrones: {r.compatible_buses?.join(', ')}</small>
                        </div>
                        <strong>
                          {numeric(r.stock)} {r.unit}
                        </strong>
                      </>
                    )}
                  </div>
                ))
              ) : (
                <Empty title="Sin coincidencias" />
              )}
            </div>
            <Pager
              total={rows.data.total}
              at={detailPage}
              size={25}
              busy={rows.isFetching}
              onChange={(v) =>
                update({
                  [part === 'needs'
                    ? 'needsOffset'
                    : part === 'positions'
                      ? 'positionsOffset'
                      : 'alternativesOffset']: String(v),
                })
              }
            />
          </>
        )}
        <details className="stock-source">
          <summary>Detalle de la fuente</summary>
          <p>
            Stock: {date(metadata.captured_at || '')} · Demanda al {date(metadata.cutoff || '')}
          </p>
          <p>
            Alcance:{' '}
            {metadata.scope?.kind === 'all'
              ? 'Todas las sedes, reporte completo'
              : metadata.scope?.kind === 'warehouse'
                ? `Sede ${stockSiteLabel(metadata.scope.warehouse || '', metadata.warehouse_sites)}, completo`
                : 'Parcial'}
          </p>
        </details>
        <footer className="stock-actions">
          <a
            className="link-button"
            href={`/app/catalogo/codigos/${encodeURIComponent(code)}?${origin}`}
          >
            Abrir código en Catálogo
          </a>
          <a
            className="link-button"
            href={`/app/mantenimiento/programacion?${origin}&scheduleCalculation=${metadata.preventive_calculation_id}`}
          >
            Abrir Programación
          </a>
        </footer>
      </div>
    </Modal>
  );
}
