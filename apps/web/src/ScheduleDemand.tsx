import { useEffect, useRef, useState } from 'react';
import { skipToken, useQuery } from '@tanstack/react-query';
import { ChevronRight, Search } from 'lucide-react';
import { appApi, date, number } from './api';
import { navigate, useViewState } from './navigation';
import { ErrorBox, Empty } from './ui';
import { FilterToolbar } from './FilterToolbar';
import { searchHint } from './textSearch';
import { parseScheduleDemandProduct } from './scheduleDemandProduct';
import { scheduleDemandKey } from './scheduleDemandQuery';

type Product = {
  code: string;
  component: string;
  description: string;
  unit: string;
  quantity: number;
  events: number;
  buses: number;
  known_cost: number;
  missing_price_events: number;
  needs: string[];
};
type Need = {
  need_id: string;
  padron: string;
  family: string;
  maintenance_type: string;
  projected_date: string;
  original_code: string;
  code: string;
  component: string;
  system: string;
  description: string;
  quantity: number | null;
  unit: string;
  selection_origin: 'padron' | 'flota' | 'unresolved';
  selection_evidence: {
    date: string | null;
    work_order: string;
    padron: string;
    code: string;
    unit: string;
    description: string;
  };
  issues: string[];
  estimated_cost: number | null;
};
type Page<T> = {
  items: T[];
  total: number;
  offset: number;
  limit: number;
  calculation_id: string;
};

const base = '/proyeccion/preventiva';
const money = new Intl.NumberFormat('es-PE', { style: 'currency', currency: 'PEN' });
const reasonLabels: Record<string, string> = {
  CODIGO_COMPATIBLE_NO_RESUELTO: 'No hay un código nuevo compatible en el historial.',
  COMPONENTE_AMBIGUO: 'El componente o sistema no está identificado de forma única.',
  CANTIDAD_NO_VALIDA: 'La cantidad del plan necesita revisión.',
  UNIDAD_NO_RESUELTA: 'La unidad no está identificada.',
  UNIDAD_NO_CONVERTIBLE: 'No se puede convertir la unidad con seguridad.',
  PRECIO_UNIDAD_NO_VERIFICABLE: 'La unidad del precio necesita confirmación.',
};

export function ScheduleDemand({
  calculationId,
  onSelectVehicle,
}: {
  calculationId: string;
  onSelectVehicle: (padron: string, calculation: string) => void;
}) {
  const lastCalculation = useRef(calculationId);
  const [period, setPeriod] = useViewState('demandPeriod', 90);
  const [view, setView] = useViewState<'products' | 'unresolved'>('demandView', 'products');
  const [query, setQuery] = useViewState('demandQuery', '');
  const [search, setSearch] = useState(query);
  const [productOffset, setProductOffset] = useViewState('demandProductOffset', 0);
  const [unresolvedOffset, setUnresolvedOffset] = useViewState('demandUnresolvedOffset', 0);
  const [selectedKey, setSelectedKey] = useViewState<string | null>('demandProduct', null);
  const [breakdownOffset, setBreakdownOffset] = useViewState('demandBreakdownOffset', 0);

  useEffect(() => {
    if (lastCalculation.current === calculationId) return;
    lastCalculation.current = calculationId;
    setSelectedKey(null);
    setProductOffset(0);
    setUnresolvedOffset(0);
    setBreakdownOffset(0);
    // useViewState setters are intentionally excluded: their identity is recreated on render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [calculationId]);

  useEffect(() => {
    const timer = setTimeout(() => setSearch(query), 250);
    return () => clearTimeout(timer);
  }, [query]);

  const products = useQuery({
    queryKey: [...scheduleDemandKey(calculationId), 'products', period, search, productOffset],
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({
        calculation_id: calculationId,
        period_days: String(period),
        query: search,
        offset: String(productOffset),
        limit: '50',
      });
      return appApi<Page<Product>>(`${base}/demanda?${params}`, { signal });
    },
    enabled: view === 'products' && Boolean(calculationId),
    staleTime: Infinity,
  });
  const unresolved = useQuery({
    queryKey: [...scheduleDemandKey(calculationId), 'unresolved', period, search, unresolvedOffset],
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({
        calculation_id: calculationId,
        period_days: String(period),
        query: search,
        offset: String(unresolvedOffset),
        limit: '25',
      });
      return appApi<Page<Need>>(`${base}/demanda/por-resolver?${params}`, { signal });
    },
    enabled: view === 'unresolved' && Boolean(calculationId),
    staleTime: Infinity,
  });
  const selected = parseScheduleDemandProduct(selectedKey);
  const breakdown = useQuery({
    queryKey: [
      ...scheduleDemandKey(calculationId),
      'breakdown',
      period,
      selected?.code,
      selected?.unit,
      breakdownOffset,
    ],
    queryFn: selected
      ? ({ signal }) => {
          const params = new URLSearchParams({
            calculation_id: calculationId,
            period_days: String(period),
            code: selected.code,
            unit: selected.unit,
            offset: String(breakdownOffset),
            limit: '25',
          });
          return appApi<Page<Need>>(`${base}/demanda/necesidades?${params}`, { signal });
        }
      : skipToken,
    enabled: view === 'products' && Boolean(calculationId),
    staleTime: Infinity,
  });

  const changePeriod = (value: number) => {
    setPeriod(value);
    setProductOffset(0);
    setUnresolvedOffset(0);
    setBreakdownOffset(0);
    setSelectedKey(null);
  };
  const productPage = products.data;
  const unresolvedPage = unresolved.data;
  if (!calculationId) return <p role="status">Esperando la publicación de mantenimiento…</p>;
  return (
    <section className="schedule-demand" aria-labelledby="schedule-demand-heading">
      <header className="schedule-section-heading">
        <h2 id="schedule-demand-heading">Demanda de repuestos</h2>
      </header>
      <FilterToolbar className="schedule-demand-filters">
        <label className="search-label">
          {view === 'products' ? 'Buscar producto' : 'Buscar padrón o componente'}
          <div className="input-icon">
            <Search size={17} />
            <input
              aria-label={
                view === 'products' ? 'Buscar producto en demanda' : 'Buscar padrón o componente'
              }
              title={searchHint}
              placeholder={view === 'products' ? 'Descripción o código…' : 'Padrón o componente…'}
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setProductOffset(0);
                setUnresolvedOffset(0);
              }}
            />
          </div>
        </label>
        <label>
          Demanda para
          <select
            aria-label="Período de demanda"
            value={period}
            onChange={(event) => changePeriod(Number(event.target.value))}
          >
            {[30, 60, 90].map((days) => (
              <option value={days} key={days}>
                Próximos {days} días
              </option>
            ))}
          </select>
        </label>
      </FilterToolbar>
      <nav className="schedule-demand-tabs" aria-label="Vistas de demanda">
        <button
          className={view === 'products' ? 'selected' : ''}
          aria-pressed={view === 'products'}
          onClick={() => setView('products')}
        >
          Productos previstos
        </button>
        <button
          className={view === 'unresolved' ? 'selected' : ''}
          aria-pressed={view === 'unresolved'}
          onClick={() => setView('unresolved')}
        >
          Por resolver
        </button>
      </nav>

      {view === 'products' ? (
        <>
          {products.error && (
            <ErrorBox error={products.error} retry={() => void products.refetch()} />
          )}
          {!productPage && !products.error && <p role="status">Cargando productos previstos…</p>}
          {productPage && productPage.total > 0 && (
            <div className="schedule-demand-header" aria-hidden="true">
              <span>Producto / código</span>
              <span>Cantidad</span>
              <span>Alcance</span>
              <span>Costo conocido</span>
              <span />
            </div>
          )}
          {productPage?.items.map((product) => {
            const key = JSON.stringify({ code: product.code, unit: product.unit });
            const open = selected?.code === product.code && selected.unit === product.unit;
            return (
              <article className={`schedule-demand-product${open ? ' is-open' : ''}`} key={key}>
                <button
                  className="schedule-demand-product-row"
                  aria-expanded={open}
                  onClick={() => {
                    setSelectedKey(open ? null : key);
                    setBreakdownOffset(0);
                  }}
                >
                  <span className="schedule-demand-product-name">
                    <strong>{product.description || product.component}</strong>
                    <small>{product.code}</small>
                  </span>
                  <span>
                    {number(product.quantity)} {product.unit}
                  </span>
                  <span>
                    {number(product.buses)} buses · {number(product.events)} MP
                  </span>
                  <span>
                    {product.missing_price_events > 0 && product.known_cost > 0
                      ? money.format(product.known_cost)
                      : product.missing_price_events > 0
                        ? 'Sin costo conocido'
                        : money.format(product.known_cost)}
                    {product.missing_price_events > 0 && <small>Costo parcial</small>}
                  </span>
                  <ChevronRight size={18} aria-hidden="true" />
                </button>
                {open && (
                  <div className="schedule-demand-breakdown">
                    {breakdown.error && (
                      <ErrorBox error={breakdown.error} retry={() => void breakdown.refetch()} />
                    )}
                    {!breakdown.data && !breakdown.error && <p role="status">Cargando buses…</p>}
                    {breakdown.data?.items.map((need) => (
                      <article className="schedule-demand-need" key={need.need_id}>
                        <button
                          className="schedule-demand-need-row"
                          onClick={() => onSelectVehicle(need.padron, calculationId)}
                        >
                          <span>
                            <strong>Padrón {need.padron}</strong>
                            <small>
                              {need.family || 'Sin familia'} · {need.maintenance_type}
                            </small>
                          </span>
                          <span>
                            {need.projected_date ? date(need.projected_date) : 'Sin estimación'}
                          </span>
                          <span>
                            {number(need.quantity)} {need.unit}
                          </span>
                          <span>
                            Historial{' '}
                            {need.selection_origin === 'padron' ? 'del padrón' : 'de la flota'}
                          </span>
                        </button>
                        <details className="schedule-demand-evidence">
                          <summary>Salida de referencia</summary>
                          {need.selection_evidence.date ? (
                            <p>
                              {date(need.selection_evidence.date)} · OT{' '}
                              {need.selection_evidence.work_order || '—'}
                              {' · '}Padrón {need.selection_evidence.padron || '—'}
                              {' · '}
                              {need.selection_evidence.description || 'Descripción no disponible'}
                              {' · '}
                              {need.selection_evidence.code || 'Sin código'}
                            </p>
                          ) : (
                            <p>No hay una salida compatible de referencia.</p>
                          )}
                          {need.selection_evidence.padron &&
                            need.selection_evidence.padron !== need.padron && (
                              <button
                                className="text-button"
                                onClick={() =>
                                  onSelectVehicle(need.selection_evidence.padron, calculationId)
                                }
                              >
                                Abrir padrón de origen
                              </button>
                            )}
                        </details>
                      </article>
                    ))}
                    {breakdown.data?.total === 0 && (
                      <Empty title="Sin necesidades para este período." />
                    )}
                    {breakdown.data && breakdown.data.total > 25 && (
                      <nav className="pagination" aria-label="Necesidades del producto">
                        <span>
                          {breakdownOffset + 1}–
                          {Math.min(breakdownOffset + 25, breakdown.data.total)} de{' '}
                          {breakdown.data.total}
                        </span>
                        <button
                          className="button"
                          disabled={!breakdownOffset || breakdown.isFetching}
                          onClick={() => setBreakdownOffset(Math.max(0, breakdownOffset - 25))}
                        >
                          Anterior
                        </button>
                        <button
                          className="button"
                          disabled={
                            breakdownOffset + 25 >= breakdown.data.total || breakdown.isFetching
                          }
                          onClick={() => setBreakdownOffset(breakdownOffset + 25)}
                        >
                          Siguiente
                        </button>
                      </nav>
                    )}
                  </div>
                )}
              </article>
            );
          })}
          {productPage?.total === 0 && (
            <Empty title="No hay productos previstos para este período." />
          )}
          {productPage && productPage.total > 50 && (
            <nav className="pagination" aria-label="Productos previstos">
              <span>
                {productOffset + 1}–{Math.min(productOffset + 50, productPage.total)} de{' '}
                {productPage.total}
              </span>
              <button
                className="button"
                disabled={!productOffset || products.isFetching}
                onClick={() => setProductOffset(Math.max(0, productOffset - 50))}
              >
                Anterior
              </button>
              <button
                className="button"
                disabled={productOffset + 50 >= productPage.total || products.isFetching}
                onClick={() => setProductOffset(productOffset + 50)}
              >
                Siguiente
              </button>
            </nav>
          )}
        </>
      ) : (
        <>
          {unresolved.error && (
            <ErrorBox error={unresolved.error} retry={() => void unresolved.refetch()} />
          )}
          {!unresolvedPage && !unresolved.error && (
            <p role="status">Cargando casos por resolver…</p>
          )}
          {unresolvedPage?.items.map((need) => (
            <article className="schedule-unresolved-row" key={need.need_id}>
              <button
                className="schedule-unresolved-main"
                onClick={() => onSelectVehicle(need.padron, calculationId)}
              >
                <span>
                  <strong>
                    Padrón {need.padron} · {need.maintenance_type}
                  </strong>
                  <small>
                    {need.component || 'Componente sin identificar'} ·{' '}
                    {need.original_code || 'Sin código de plan'}
                  </small>
                </span>
                <span>{need.projected_date ? date(need.projected_date) : 'Sin estimación'}</span>
                <span>{need.issues.map((issue) => reasonLabels[issue] || issue).join(' ')}</span>
              </button>
              {need.component && (
                <button
                  className="text-button schedule-unresolved-catalog"
                  onClick={() =>
                    navigate(
                      `/app/catalogo/componentes?query=${encodeURIComponent(need.component)}`,
                    )
                  }
                >
                  Abrir componente en Catálogo
                </button>
              )}
            </article>
          ))}
          {unresolvedPage?.total === 0 && (
            <Empty title="No hay necesidades por resolver en este período." />
          )}
          {unresolvedPage && unresolvedPage.total > 25 && (
            <nav className="pagination" aria-label="Casos por resolver">
              <span>
                {unresolvedOffset + 1}–{Math.min(unresolvedOffset + 25, unresolvedPage.total)} de{' '}
                {unresolvedPage.total}
              </span>
              <button
                className="button"
                disabled={!unresolvedOffset || unresolved.isFetching}
                onClick={() => setUnresolvedOffset(Math.max(0, unresolvedOffset - 25))}
              >
                Anterior
              </button>
              <button
                className="button"
                disabled={unresolvedOffset + 25 >= unresolvedPage.total || unresolved.isFetching}
                onClick={() => setUnresolvedOffset(unresolvedOffset + 25)}
              >
                Siguiente
              </button>
            </nav>
          )}
        </>
      )}
    </section>
  );
}
