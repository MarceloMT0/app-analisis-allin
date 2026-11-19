import { kilometers } from './distanceFormat';
import { SiteFilter } from './SiteFilter';
import { FilterToolbar } from './FilterToolbar';
import { SummaryStrip } from './Visuals';
import { navigate, useViewState } from './navigation';
import { MultiSelectFilter } from './MultiSelectFilter';
import { queryParams } from './queryFilters';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Boxes, BusFront, CalendarDays, CircleDollarSign, Layers3 } from 'lucide-react';
import { useMemo } from 'react';

import {
  appApi,
  date,
  number,
  type AnalysisComponent,
  type AnalysisComponentRankingDimension,
  type AnalysisComponentRankingMetric,
} from './api';
import { Empty, ErrorBox } from './ui';

const currency = (value: number | null) =>
  value == null
    ? '—'
    : new Intl.NumberFormat('es-PE', {
        style: 'currency',
        currency: 'PEN',
        maximumFractionDigits: 0,
      }).format(value);

function ComponentEvolution({ points }: { points: AnalysisComponent['evolution'] }) {
  if (!points.length) return <Empty title="No hay salidas en este periodo" />;
  const max = Math.max(1, ...points.map((point) => point.outputs));
  const width = Math.max(720, points.length * 52);
  const paddingX = 28;
  const plotTop = 34;
  const plotHeight = 190;
  const plotBottom = plotTop + plotHeight;
  const usableWidth = width - paddingX * 2;
  const coordinates = points.map((point, index) => ({
    ...point,
    x:
      paddingX +
      (points.length === 1 ? usableWidth / 2 : (index / (points.length - 1)) * usableWidth),
    y: plotTop + (1 - point.outputs / max) * plotHeight,
  }));
  return (
    <div className="analysis-chart-scroll" tabIndex={0} aria-label="Salidas del componente por mes">
      <svg
        className="analysis-line-chart"
        width={width}
        height="285"
        viewBox={`0 0 ${width} 285`}
        role="img"
        aria-label="Número de salidas del componente por mes"
      >
        {[0, 0.25, 0.5, 0.75, 1].map((level) => (
          <line
            className="analysis-line-grid"
            key={level}
            x1={paddingX}
            x2={width - paddingX}
            y1={plotTop + level * plotHeight}
            y2={plotTop + level * plotHeight}
          />
        ))}
        <polyline
          className="analysis-line-series"
          points={coordinates.map((point) => `${point.x},${point.y}`).join(' ')}
        />
        {coordinates.map((point) => (
          <g key={point.month}>
            <circle className="analysis-line-point" cx={point.x} cy={point.y} r="4" />
            <text className="analysis-line-value" x={point.x} y={Math.max(14, point.y - 10)}>
              {number(point.outputs)}
            </text>
            <text className="analysis-line-month" x={point.x} y={plotBottom + 29}>
              {point.month}
            </text>
          </g>
        ))}
      </svg>
    </div>
  );
}

export function AnalysisComponentView() {
  const [site, setSite] = useViewState<string[]>('site', []);
  const [calculation] = useViewState('outputsCalculation', '');
  const [component, setComponent] = useViewState('component', '');
  const [system, setSystem] = useViewState('system', '');
  const [dateFrom, setDateFrom] = useViewState('dateFrom', '');
  const [dateTo, setDateTo] = useViewState('dateTo', '');
  const [family, setFamily] = useViewState<string[]>('family', []);
  const [padron, setPadron] = useViewState<string[]>('padron', []);
  const [condition, setCondition] = useViewState<string[]>('condition', []);
  const [unit, setUnit] = useViewState<string[]>('unit', []);
  const [rankingDimension, setRankingDimension] = useViewState<AnalysisComponentRankingDimension>(
    'rankingDimension',
    'padron',
  );
  const [rankingMetric, setRankingMetric] = useViewState<AnalysisComponentRankingMetric>(
    'rankingMetric',
    'outputs',
  );

  const params = useMemo(() => {
    const value = queryParams({
      site,
      calculation_id: calculation,
      ranking_dimension: rankingDimension,
      ranking_metric: rankingMetric,
      component: component,
      system: system,
      date_from: dateFrom,
      date_to: dateTo,
      family: family,
      padron: padron,
      condition: condition,
      unit: unit,
    });
    return value.toString();
  }, [
    site,
    calculation,
    component,
    condition,
    dateFrom,
    dateTo,
    family,
    padron,
    rankingDimension,
    rankingMetric,
    system,
    unit,
  ]);

  const query = useQuery({
    queryKey: [
      'analysis-component',
      site,
      calculation,
      component,
      system,
      dateFrom,
      dateTo,
      family,
      padron,
      condition,
      unit,
      rankingDimension,
      rankingMetric,
    ],
    queryFn: ({ signal }) =>
      appApi<AnalysisComponent>(`/analisis/componentes?${params}`, { signal }),
    placeholderData: keepPreviousData,
  });
  const data = query.data;
  const selectedIdentity = component && system ? `${component}\u001f${system}` : '';
  const activeFilters = [
    site.length,
    dateFrom,
    dateTo,
    family.length,
    padron.length,
    condition.length,
    unit.length,
  ].filter(Boolean).length;

  function selectIdentity(value: string) {
    const [nextComponent = '', nextSystem = ''] = value.split('\u001f');
    setComponent(nextComponent);
    setSystem(nextSystem);
    setDateFrom('');
    setDateTo('');
    setFamily([]);
    setPadron([]);
    setCondition([]);
    setUnit([]);
  }

  function clearFilters() {
    setSite([]);
    setDateFrom('');
    setDateTo('');
    setFamily([]);
    setPadron([]);
    setCondition([]);
    setUnit([]);
  }

  if (query.error && !data)
    return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  if (query.isPending || !data) return <Empty title="Preparando componentes…" />;

  const maxRanking = Math.max(
    1,
    ...data.ranking.map((item) =>
      rankingMetric === 'cost' ? (item.estimated_cost ?? 0) : item.outputs,
    ),
  );

  return (
    <section className="analysis-view analysis-component-view" aria-label="Análisis por componente">
      {query.error && (
        <div className="analysis-inline-error">
          <ErrorBox error={query.error} retry={() => void query.refetch()} />
        </div>
      )}

      <div className="component-analysis-picker">
        <div>
          <span className="eyebrow">ANÁLISIS POR COMPONENTE</span>
          <h2>{component || 'Selecciona qué componente quieres analizar'}</h2>
          <p>{system || 'Consulta sus salidas, códigos ERP y los padrones donde se concentra.'}</p>
          {component && system && (
            <button
              className="text-button"
              onClick={() =>
                navigate(
                  `/app/analisis/vida-historica?${queryParams({ component, system })}`,
                  false,
                )
              }
            >
              Consultar vida histórica →
            </button>
          )}
        </div>
        <label>
          Componente controlado
          <select value={selectedIdentity} onChange={(event) => selectIdentity(event.target.value)}>
            <option value="">Seleccionar…</option>
            {data.component_options.map((option) => {
              const value = `${option.component}\u001f${option.system}`;
              return (
                <option key={value} value={value}>
                  {option.component} · {option.system}
                </option>
              );
            })}
          </select>
        </label>
      </div>

      {data.selection_required ? (
        <Empty title="Elige un componente para comenzar">
          La información se mostrará separada por Componente Controlado y Sistema.
        </Empty>
      ) : (
        <>
          <FilterToolbar
            className="analysis-filters component-analysis-filters"
            additionalSelections={[
              ...(dateFrom
                ? [
                    {
                      key: 'dateFrom',
                      label: 'Desde',
                      value: date(dateFrom),
                      remove: () => setDateFrom(''),
                    },
                  ]
                : []),
              ...(dateTo
                ? [
                    {
                      key: 'dateTo',
                      label: 'Hasta',
                      value: date(dateTo),
                      remove: () => setDateTo(''),
                    },
                  ]
                : []),
            ]}
          >
            <label>
              Desde
              <input
                type="date"
                value={dateFrom}
                min={data.min_date || undefined}
                max={dateTo || data.max_date || undefined}
                onChange={(event) => setDateFrom(event.target.value)}
              />
            </label>
            <label>
              Hasta
              <input
                type="date"
                value={dateTo}
                min={dateFrom || data.min_date || undefined}
                max={data.max_date || undefined}
                onChange={(event) => setDateTo(event.target.value)}
              />
            </label>
            <SiteFilter
              calculation={data?.calculation_id || calculation}
              selected={site}
              onChange={setSite}
            />
            <MultiSelectFilter
              label="Familia"
              emptyLabel="Todas"
              options={(data.families ?? []).map((value) => ({ value: value, label: value }))}
              selected={family}
              onChange={(values) => {
                setFamily(values);
              }}
            />
            <MultiSelectFilter
              label="Padrón"
              emptyLabel="Todos"
              options={(data.padrones ?? []).map((value) => ({ value: value, label: value }))}
              selected={padron}
              onChange={(values) => {
                setPadron(values);
              }}
            />
            <MultiSelectFilter
              label="Condición"
              emptyLabel="Todas"
              options={data.conditions}
              selected={condition}
              onChange={(values) => {
                setCondition(values);
              }}
            />
            <MultiSelectFilter
              label="Unidad"
              emptyLabel="Todas"
              options={(data.units ?? []).map((value) => ({ value: value, label: value }))}
              selected={unit}
              onChange={(values) => {
                setUnit(values);
              }}
            />
            <button
              className="text-button analysis-clear"
              disabled={!activeFilters}
              onClick={clearFilters}
            >
              Limpiar{activeFilters ? ` (${activeFilters})` : ''}
            </button>
          </FilterToolbar>

          <div className="analysis-period">
            <CalendarDays size={16} />
            <span>
              {date(dateFrom || data.min_date)} — {date(dateTo || data.max_date)}
            </span>
            {query.isPlaceholderData && <small>Actualizando selección…</small>}
          </div>

          <SummaryStrip
            label="Resumen del componente"
            items={[
              {
                label: 'Salidas registradas',
                icon: Layers3,
                value: number(data.kpis.outputs),
                hint: 'Movimientos netos clasificados',
              },
              {
                label: 'Padrones afectados',
                icon: BusFront,
                value: number(data.kpis.affected_vehicles),
                hint: 'Con al menos una salida',
              },
              {
                label: 'Códigos ERP usados',
                icon: Boxes,
                value: number(data.kpis.erp_codes),
                hint: 'Asociados al componente',
              },
              {
                label: 'Costo referencial',
                icon: CircleDollarSign,
                value: currency(data.kpis.estimated_cost),
                hint: data.kpis.unpriced_outputs
                  ? `${number(data.kpis.unpriced_outputs)} sin precio`
                  : 'Cobertura completa',
              },
              {
                label: 'Última salida',
                icon: CalendarDays,
                value: date(data.kpis.latest_movement_date),
                hint: 'Dentro de la selección',
              },
            ]}
          />

          <div className="component-quantity-strip" aria-label="Cantidades por unidad">
            <div>
              <Layers3 size={17} />
              <strong>Cantidad registrada</strong>
              <span>Separada por unidad para no mezclar medidas.</span>
            </div>
            {data.quantities_by_unit.map((item) => (
              <article key={item.unit}>
                <strong>
                  {number(item.quantity)} {item.unit}
                </strong>
                <small>{number(item.outputs)} salidas</small>
              </article>
            ))}
            {!data.quantities_by_unit.length && <small>Sin cantidades para estos filtros.</small>}
          </div>

          <div className="analysis-grid component-analysis-grid">
            <article className="analysis-panel">
              <header>
                <div>
                  <h2>Salidas en el tiempo</h2>
                  <p>Cómo cambia el número de entregas de este componente.</p>
                </div>
              </header>
              <ComponentEvolution points={data.evolution} />
            </article>
            <article className="analysis-panel ranking-panel">
              <header>
                <div>
                  <h2>Dónde se concentra</h2>
                  <p>Los diez grupos con mayor impacto.</p>
                </div>
                <div className="analysis-ranking-controls">
                  <label>
                    Agrupar
                    <select
                      value={rankingDimension}
                      onChange={(event) =>
                        setRankingDimension(event.target.value as AnalysisComponentRankingDimension)
                      }
                    >
                      {data.ranking_dimensions.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Medir por
                    <select
                      value={rankingMetric}
                      onChange={(event) =>
                        setRankingMetric(event.target.value as AnalysisComponentRankingMetric)
                      }
                    >
                      {data.ranking_metrics.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
              </header>
              {data.ranking.length ? (
                <ol className="analysis-ranking">
                  {data.ranking.map((item) => {
                    const raw =
                      rankingMetric === 'cost' ? (item.estimated_cost ?? 0) : item.outputs;
                    return (
                      <li key={item.label}>
                        <div>
                          <span className="analysis-rank-label">{item.label}</span>
                          <strong>
                            {rankingMetric === 'cost'
                              ? currency(item.estimated_cost)
                              : number(item.outputs)}
                          </strong>
                        </div>
                        <div className="analysis-rank-track">
                          <span style={{ width: `${Math.max(2, (raw / maxRanking) * 100)}%` }} />
                        </div>
                        <small>
                          {number(item.outputs)} salidas · {number(item.affected_vehicles)} padrones
                        </small>
                      </li>
                    );
                  })}
                </ol>
              ) : (
                <Empty title="No hay resultados para ordenar" />
              )}
            </article>
          </div>

          <article className="analysis-panel component-recent-panel">
            <header>
              <div>
                <h2>Salidas recientes</h2>
                <p>Se muestran las 40 más recientes de {number(data.recent_total)} resultados.</p>
              </div>
              <span className="component-recent-context">
                <BusFront size={16} /> {number(data.kpis.affected_families)} familias{' '}
                <Boxes size={16} /> {number(data.kpis.erp_codes)} códigos
              </span>
            </header>
            <div className="component-movement-scroll">
              <div
                className="component-movement-table"
                role="table"
                aria-label="Salidas recientes del componente"
              >
                <div className="component-movement-head" role="row">
                  <span>Fecha / km</span>
                  <span>Padrón / familia</span>
                  <span>OT</span>
                  <span>Código y descripción ERP</span>
                  <span>Cantidad</span>
                  <span>Costo ref.</span>
                </div>
                {data.recent_movements.map((movement) => (
                  <div className="component-movement-row" role="row" key={movement.id}>
                    <span>
                      <strong>{date(movement.movement_date)}</strong>
                      <small>
                        {movement.odometer_km == null
                          ? 'Sin km'
                          : `${kilometers(movement.odometer_km)} km`}
                      </small>
                    </span>
                    <span>
                      <strong>Padrón {movement.padron}</strong>
                      <small>{movement.family}</small>
                    </span>
                    <span>{movement.work_order || '—'}</span>
                    <span>
                      <strong>{movement.code}</strong>
                      <small>
                        {movement.description || 'Sin descripción ERP'} ·{' '}
                        {movement.condition || 'Sin condición'}
                      </small>
                    </span>
                    <span>
                      <strong>
                        {number(movement.quantity)} {movement.unit}
                      </strong>
                    </span>
                    <span>{currency(movement.estimated_cost)}</span>
                  </div>
                ))}
                {!data.recent_movements.length && (
                  <Empty title="No hay salidas con estos filtros" />
                )}
              </div>
            </div>
          </article>

          <footer className="analysis-source-note">
            <CircleDollarSign size={16} />
            <span>
              Las salidas provienen del cálculo publicado. Los costos son referenciales y no
              representan el costo contable de la OT.
            </span>
          </footer>
        </>
      )}
    </section>
  );
}
