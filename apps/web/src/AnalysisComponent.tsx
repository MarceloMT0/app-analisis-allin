import { kilometers } from './distanceFormat';
import { SiteFilter } from './SiteFilter';
import { FilterToolbar } from './FilterToolbar';
import { SummaryStrip } from './Visuals';
import { navigate, updateDetailQuery, useLocation } from './navigation';
import { MultiSelectFilter } from './MultiSelectFilter';
import { queryParams, type ViewQueryPatch } from './queryFilters';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Boxes, BusFront, CalendarDays, CircleDollarSign, Layers3 } from 'lucide-react';
import { useMemo } from 'react';

import { appApi, date, number, type AnalysisComponent } from './api';
import { Empty, ErrorBox } from './ui';
import { costFormatter } from './analysisCost';
import {
  analysisComponentRequest,
  analysisComponentSelection,
  clearComponentFilters,
  componentIdentity,
  readAnalysisComponentScope,
  type AnalysisComponentScope,
} from './analysisComponentScope';

const currency = costFormatter(0, '—');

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

function changeComponentQuery(patch: ViewQueryPatch) {
  updateDetailQuery({ offset: null, ...patch });
}

function selectIdentity(value: string) {
  changeComponentQuery(analysisComponentSelection(value));
}

function ComponentChooser({
  component,
  system,
  data,
}: {
  component: string;
  system: string;
  data: AnalysisComponent;
}) {
  const selectedIdentity = component && system ? componentIdentity(component, system) : '';
  return (
    <div className="component-analysis-picker">
      <div>
        <span className="eyebrow">ANÁLISIS POR COMPONENTE</span>
        <h2>{component || 'Selecciona qué componente quieres analizar'}</h2>
        <p>{system || 'Consulta sus salidas, códigos ERP y los padrones donde se concentra.'}</p>
        {component && system && (
          <button
            className="text-button"
            onClick={() =>
              navigate(`/app/analisis/vida-historica?${queryParams({ component, system })}`, false)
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
            const value = componentIdentity(option.component, option.system);
            return (
              <option key={value} value={value}>
                {option.component} · {option.system}
              </option>
            );
          })}
        </select>
      </label>
    </div>
  );
}

function componentDateChips({ dateFrom, dateTo }: AnalysisComponentScope) {
  return (
    [
      ['dateFrom', 'Desde', dateFrom],
      ['dateTo', 'Hasta', dateTo],
    ] as const
  ).flatMap(([key, label, value]) =>
    value
      ? [{ key, label, value: date(value), remove: () => changeComponentQuery({ [key]: null }) }]
      : [],
  );
}

function ComponentDateFields({
  data,
  dateFrom,
  dateTo,
}: {
  data: AnalysisComponent;
  dateFrom: string;
  dateTo: string;
}) {
  return (
    <>
      <label>
        Desde
        <input
          type="date"
          value={dateFrom}
          min={data.min_date || undefined}
          max={dateTo || data.max_date || undefined}
          onChange={(event) => changeComponentQuery({ dateFrom: event.target.value || null })}
        />
      </label>
      <label>
        Hasta
        <input
          type="date"
          value={dateTo}
          min={dateFrom || data.min_date || undefined}
          max={data.max_date || undefined}
          onChange={(event) => changeComponentQuery({ dateTo: event.target.value || null })}
        />
      </label>
    </>
  );
}

function componentFilterOptions(values?: string[]) {
  return (values ?? []).map((value) => ({ value, label: value }));
}

function ComponentFilters({
  scope,
  data,
}: {
  scope: AnalysisComponentScope;
  data: AnalysisComponent;
}) {
  const { site, calculation, dateFrom, dateTo, family, padron, condition, unit } = scope;
  const activeFilters = [
    site.length,
    dateFrom,
    dateTo,
    family.length,
    padron.length,
    condition.length,
    unit.length,
  ].filter(Boolean).length;
  const filters = [
    {
      key: 'family',
      label: 'Familia',
      emptyLabel: 'Todas',
      options: componentFilterOptions(data.families),
    },
    {
      key: 'padron',
      label: 'Padrón',
      emptyLabel: 'Todos',
      options: componentFilterOptions(data.padrones),
    },
    { key: 'condition', label: 'Condición', emptyLabel: 'Todas', options: data.conditions },
    {
      key: 'unit',
      label: 'Unidad',
      emptyLabel: 'Todas',
      options: componentFilterOptions(data.units),
    },
  ] as const;
  return (
    <FilterToolbar
      className="analysis-filters component-analysis-filters"
      additionalSelections={componentDateChips(scope)}
    >
      <ComponentDateFields data={data} dateFrom={dateFrom} dateTo={dateTo} />
      <SiteFilter
        calculation={data.calculation_id || calculation}
        selected={site}
        onChange={(values) => changeComponentQuery({ site: values })}
      />
      {filters.map(({ key, label, emptyLabel, options }) => (
        <MultiSelectFilter
          key={key}
          label={label}
          emptyLabel={emptyLabel}
          options={options}
          selected={scope[key]}
          onChange={(values) => changeComponentQuery({ [key]: values })}
        />
      ))}
      <button
        className="text-button analysis-clear"
        disabled={!activeFilters}
        onClick={() => changeComponentQuery(clearComponentFilters)}
      >
        Limpiar{activeFilters ? ` (${activeFilters})` : ''}
      </button>
    </FilterToolbar>
  );
}

function ComponentPeriod({
  data,
  scope,
  updating,
}: {
  data: AnalysisComponent;
  scope: AnalysisComponentScope;
  updating: boolean;
}) {
  return (
    <div className="analysis-period">
      <CalendarDays size={16} />
      <span>
        {date(scope.dateFrom || data.min_date)} — {date(scope.dateTo || data.max_date)}
      </span>
      {updating && <small>Actualizando selección…</small>}
    </div>
  );
}

function ComponentHighlights({ data }: { data: AnalysisComponent }) {
  return (
    <>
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
    </>
  );
}

function ComponentRanking({
  data,
  rankingDimension,
  rankingMetric,
}: {
  data: AnalysisComponent;
  rankingDimension: string;
  rankingMetric: string;
}) {
  const cost = rankingMetric === 'cost';
  const maxRanking = Math.max(
    1,
    ...data.ranking.map((item) => (cost ? (item.estimated_cost ?? 0) : item.outputs)),
  );
  const setRankingDimension = (value: string) =>
    changeComponentQuery({ rankingDimension: value === 'padron' ? null : value });
  const setRankingMetric = (value: string) =>
    changeComponentQuery({ rankingMetric: value === 'outputs' ? null : value });
  return (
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
              onChange={(event) => setRankingDimension(event.target.value)}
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
              onChange={(event) => setRankingMetric(event.target.value)}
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
            const raw = cost ? (item.estimated_cost ?? 0) : item.outputs;
            return (
              <li key={item.label}>
                <div>
                  <span className="analysis-rank-label">{item.label}</span>
                  <strong>{cost ? currency(item.estimated_cost) : number(item.outputs)}</strong>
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
  );
}

function ComponentRecent({ data }: { data: AnalysisComponent }) {
  return (
    <article className="analysis-panel component-recent-panel">
      <header>
        <div>
          <h2>Salidas recientes</h2>
          <p>Se muestran las 40 más recientes de {number(data.recent_total)} resultados.</p>
        </div>
        <span className="component-recent-context">
          <BusFront size={16} /> {number(data.kpis.affected_families)} familias <Boxes size={16} />{' '}
          {number(data.kpis.erp_codes)} códigos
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
          {!data.recent_movements.length && <Empty title="No hay salidas con estos filtros" />}
        </div>
      </div>
    </article>
  );
}

function ComponentReadout({
  data,
  scope,
  updating,
}: {
  data: AnalysisComponent;
  scope: AnalysisComponentScope;
  updating: boolean;
}) {
  return (
    <>
      <ComponentFilters scope={scope} data={data} />
      <ComponentPeriod scope={scope} data={data} updating={updating} />
      <ComponentHighlights data={data} />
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
        <ComponentRanking
          data={data}
          rankingDimension={scope.rankingDimension}
          rankingMetric={scope.rankingMetric}
        />
      </div>
      <ComponentRecent data={data} />
      <footer className="analysis-source-note">
        <CircleDollarSign size={16} />
        <span>
          Las salidas provienen del cálculo publicado. Los costos son referenciales y no representan
          el costo contable de la OT.
        </span>
      </footer>
    </>
  );
}

export function AnalysisComponentView() {
  const location = useLocation();
  const scope = useMemo(
    () => readAnalysisComponentScope(new URL(location, window.location.origin).searchParams),
    [location],
  );
  const params = analysisComponentRequest(scope);
  const query = useQuery({
    queryKey: ['analysis-component', params],
    queryFn: ({ signal }) =>
      appApi<AnalysisComponent>(`/analisis/componentes?${params}`, { signal }),
    placeholderData: keepPreviousData,
  });
  const data = query.data;
  if (query.error && !data)
    return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  if (query.isPending || !data) return <Empty title="Preparando componentes…" />;
  return (
    <section className="analysis-view analysis-component-view" aria-label="Análisis por componente">
      {query.error && (
        <div className="analysis-inline-error">
          <ErrorBox error={query.error} retry={() => void query.refetch()} />
        </div>
      )}
      <ComponentChooser component={scope.component} system={scope.system} data={data} />
      {data.selection_required ? (
        <Empty title="Elige un componente para comenzar">
          La información se mostrará separada por Componente Controlado y Sistema.
        </Empty>
      ) : (
        <ComponentReadout data={data} scope={scope} updating={query.isPlaceholderData} />
      )}
    </section>
  );
}
