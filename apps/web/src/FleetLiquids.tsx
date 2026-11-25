import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarDays, Droplets, RefreshCw, Search } from 'lucide-react';
import { appApi, date } from './api';
import { navigate, useLocation, useViewActive } from './navigation';
import { queryParams, sameReadScope } from './queryFilters';
import { usePublicationState } from './publicationState';
import { FilterToolbar } from './FilterToolbar';
import { SiteFilter } from './SiteFilter';
import { MultiSelectFilter } from './MultiSelectFilter';
import { Empty, ErrorBox } from './ui';
import { LiquidDetail, type LiquidDetailState } from './LiquidConsumption';
import { FleetLiquidRanking } from './FleetLiquidRanking';
import { LiquidRecentOutputs } from './LiquidRecentOutputs';
import type { LiquidOptions, LiquidRanking } from './liquidConsumptionApi';
import { searchHint } from './textSearch';
import './styles/fleet-liquids.css';

const offsetOf = (raw: string | null) =>
  Number.isFinite(Number(raw)) ? Math.max(0, Math.floor(Number(raw))) : 0;
type Patch = Record<string, string | string[] | null>;
const detailKeys = [
  'vehicle',
  'liquidMonths',
  'liquidOutputs',
  'liquidOutputOffset',
  'liquidOutputFrom',
  'liquidOutputTo',
];

export default function FleetLiquids() {
  const active = useViewActive();
  const location = useLocation(),
    params = new URL(location, window.location.origin).searchParams;
  const calculation = params.get('liquidCalculation') || '',
    liquidId = params.get('liquid') || '',
    recent = params.get('liquidView') === 'recent',
    until = params.get('until') || '',
    families = params.getAll('family').filter(Boolean),
    view = params.get('view') === 'review' ? 'review' : 'comparable',
    sort = params.get('sort') === 'asc' ? 'asc' : 'desc',
    offset = offsetOf(params.get('offset')),
    query = params.get('query') || '',
    padron = params.get('vehicle') || '';
  const [search, setSearch] = useState(query),
    [refreshing, setRefreshing] = useState(false),
    [refreshError, setRefreshError] = useState<Error | null>(null);
  const client = useQueryClient();
  const publication = usePublicationState();
  function update(patch: Patch, reset = true, push = false) {
    const target = new URL(window.location.href);
    if (reset) for (const key of ['offset', ...detailKeys]) target.searchParams.delete(key);
    for (const [key, value] of Object.entries(patch)) {
      target.searchParams.delete(key);
      if (value != null)
        for (const entry of Array.isArray(value) ? value : [value])
          target.searchParams.append(key, entry);
    }
    navigate(target.pathname + target.search, false, !push);
  }
  useEffect(() => setSearch(query), [query]);
  useEffect(() => {
    if (search === query) return;
    const timer = setTimeout(() => update({ query: search || null }), 250);
    return () => clearTimeout(timer);
  }, [search, query]);
  const options = useQuery({
    queryKey: ['liquid-options', 'fleet', calculation],
    staleTime: Infinity,
    retry: false,
    queryFn: ({ signal }) =>
      appApi<LiquidOptions>(
        '/ficha/consumo-liquidos/opciones' +
          (calculation ? '?' + queryParams({ calculation_id: calculation }) : ''),
        { signal },
      ),
  });
  const metadata = options.data;
  const liquid = liquidId
    ? metadata?.liquids.find((item) => item.id === liquidId)
    : metadata?.liquids.find((item) => item.component === 'ACEITE MOTOR') || metadata?.liquids[0];
  useEffect(() => {
    if (!metadata) return;
    const patch: Patch = {};
    if (!calculation && metadata.calculation_id) {
      client.setQueryData(['liquid-options', 'fleet', metadata.calculation_id], metadata, {
        updatedAt: options.dataUpdatedAt,
      });
      patch.liquidCalculation = metadata.calculation_id;
    }
    if (!liquidId && liquid) patch.liquid = liquid.id;
    if (Object.keys(patch).length) update(patch, false);
  }, [metadata, calculation, liquidId, liquid?.id, client, options.dataUpdatedAt]);
  const end = until || metadata?.coverage_end || '';
  const validDate = Boolean(
    end &&
    (!metadata?.coverage_start || end >= metadata.coverage_start) &&
    (!metadata?.coverage_end || end <= metadata.coverage_end),
  );
  const ready = Boolean(metadata?.available && liquid && validDate);
  const base = {
    calculation_id: metadata?.calculation_id || '',
    liquid_id: liquid?.id || '',
    unit: 'GLN',
    date_to: end,
  };
  const request = queryParams({
    ...base,
    site: params.getAll('site'),
    family: families,
    view,
    sort: view === 'comparable' && sort === 'asc' ? sort : '',
    query,
    offset: String(offset),
    limit: '25',
  }).toString();
  const ranking = useQuery<LiquidRanking>({
    queryKey: ['liquid-ranking', 'fleet', request],
    enabled: ready && !recent,
    staleTime: Infinity,
    retry: false,
    placeholderData: (previous, previousQuery) =>
      sameReadScope(previousQuery?.queryKey.at(-1), request) ? previous : undefined,
    queryFn: ({ signal }) =>
      appApi<LiquidRanking>('/ficha/consumo-liquidos/ranking?' + request, { signal }),
  });
  const data = ranking.data,
    blocked = ranking.isPlaceholderData || ranking.isError || options.isFetching || !ready;
  const newer =
    calculation &&
    publication.data?.publications?.preventive_status?.calculation_id &&
    publication.data.publications.preventive_status.calculation_id !== calculation;
  async function refresh() {
    setRefreshing(true);
    setRefreshError(null);
    try {
      const next = await appApi<LiquidOptions>('/ficha/consumo-liquidos/opciones');
      if (!active.current) return;
      if (next.calculation_id)
        client.setQueryData(['liquid-options', 'fleet', next.calculation_id], next);
      if (next.calculation_id === calculation) {
        if (recent) await client.invalidateQueries({ queryKey: ['liquid-recent', calculation] });
        else {
          if (ready) await ranking.refetch();
          if (active.current) update({ offset: null });
        }
      } else
        update({
          liquidCalculation: next.calculation_id,
          liquid:
            next.liquids.find((item) => item.id === liquidId)?.id ||
            next.liquids.find((item) => item.component === 'ACEITE MOTOR')?.id ||
            next.liquids[0]?.id ||
            null,
          until: until && next.coverage_end && until > next.coverage_end ? null : until || null,
          recentOffset: null,
        });
    } catch (error) {
      setRefreshError(error as Error);
    } finally {
      setRefreshing(false);
    }
  }
  const selected = data?.items.find((item) => item.padron === padron);
  const detailState: LiquidDetailState = {
    months: [3, 6, 12].includes(Number(params.get('liquidMonths')))
      ? Number(params.get('liquidMonths'))
      : 6,
    outputs: params.get('liquidOutputs') === '1',
    offset: offsetOf(params.get('liquidOutputOffset')),
    from: params.get('liquidOutputFrom') || '',
    to: params.get('liquidOutputTo') || '',
  };
  function detailChange(patch: Partial<LiquidDetailState>) {
    const keys = {
      months: 'liquidMonths',
      outputs: 'liquidOutputs',
      offset: 'liquidOutputOffset',
      from: 'liquidOutputFrom',
      to: 'liquidOutputTo',
    };
    update(
      Object.fromEntries(
        Object.entries(patch).map(([key, value]) => [
          keys[key as keyof LiquidDetailState],
          typeof value === 'boolean' ? (value ? '1' : null) : value ? String(value) : null,
        ]),
      ),
      false,
    );
  }
  return (
    <section className="fleet-liquids" aria-label="Consumo de líquidos">
      <header className="fleet-liquid-heading">
        <div className="page-title-group">
          <span className="page-title-icon">
            <Droplets size={24} />
          </span>
          <div>
            <h1>Consumo de líquidos</h1>
            <p>
              {recent
                ? 'Consulta los padrones con más salidas y compara su evolución diaria.'
                : 'Compara las salidas de cada bus en sus últimos 15.000 km.'}
            </p>
          </div>
        </div>
        <button
          className="button secondary"
          onClick={() => void refresh()}
          disabled={refreshing || options.isFetching || ranking.isFetching}
        >
          <RefreshCw size={17} className={refreshing ? 'spin' : ''} />
          Actualizar datos
        </button>
      </header>
      {newer && (
        <div className="notice">
          Hay una publicación más reciente. Pulsa Actualizar datos para consultarla.
        </div>
      )}
      {refreshError && <ErrorBox error={refreshError} retry={() => void refresh()} />}
      {options.error && <ErrorBox error={options.error} retry={() => void options.refetch()} />}
      {options.isPending && <Empty title="Consultando líquidos…" />}
      {metadata && !metadata.available && <Empty title="Pendiente de cálculo" />}
      {metadata?.available && (
        <div
          className="liquid-tabs fleet-liquid-view-tabs"
          role="group"
          aria-label="Período de comparación"
        >
          <button
            type="button"
            aria-pressed={!recent}
            onClick={() => update({ liquidView: null }, false, true)}
          >
            Últimos 15.000 km
          </button>
          <button
            type="button"
            id="liquid-recent-view"
            aria-pressed={recent}
            onClick={() =>
              update({ liquidView: 'recent', recentVehicle: null, recentDay: null }, false, true)
            }
          >
            Salidas recientes
          </button>
        </div>
      )}
      {metadata?.available && recent && (
        <LiquidRecentOutputs
          metadata={metadata}
          liquidId={liquid?.id || ''}
          padron={params.get('recentVehicle') || ''}
          days={params.get('recentDays') === '7' ? '7' : '14'}
          selectedDate={params.get('recentDay') || ''}
          filter={params.get('recentQuery') || ''}
          offset={offsetOf(params.get('recentOffset'))}
          onLiquid={(value) =>
            update(
              {
                liquid: value,
                recentDay: null,
                recentOffset: null,
                ...Object.fromEntries(detailKeys.map((key) => [key, null])),
              },
              false,
            )
          }
          onPadron={(value) =>
            update({ recentVehicle: value || null, recentDay: null }, false, true)
          }
          onDays={(value) =>
            update(
              { recentDays: value === '14' ? null : value, recentDay: null, recentOffset: null },
              false,
            )
          }
          onDay={(value) => update({ recentDay: value }, false)}
          onFilter={(value) => update({ recentQuery: value || null, recentOffset: null }, false)}
          onPage={(value) => update({ recentOffset: value ? String(value) : null }, false)}
        />
      )}
      {metadata?.available && !recent && (
        <>
          <div className="fleet-liquid-controls">
            {!!params.getAll('site').length && (
              <p className="notice">
                Ventanas con salidas en{' '}
                {params
                  .getAll('site')
                  .map((s) => (s === '__none__' ? 'Sin sede' : s))
                  .join(', ')}
                . Recorrido y comparativos globales conservados.
              </p>
            )}
            <FilterToolbar
              className="fleet-liquid-filters"
              additionalSelections={
                until
                  ? [
                      {
                        key: 'until',
                        label: 'Hasta',
                        value: date(until),
                        remove: () => update({ until: null }),
                      },
                    ]
                  : []
              }
            >
              <label>
                <span className="fleet-liquid-label">
                  <Droplets size={16} aria-hidden="true" />
                  Líquido
                </span>
                <select
                  value={liquid?.id || ''}
                  onChange={(event) => update({ liquid: event.target.value })}
                >
                  <option value="" disabled>
                    Seleccionar líquido
                  </option>
                  {metadata.liquids.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.component} · {item.system}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <span className="fleet-liquid-label">
                  <CalendarDays size={16} aria-hidden="true" />
                  Hasta
                </span>
                <input
                  type="date"
                  value={end}
                  min={metadata.coverage_start || undefined}
                  max={metadata.coverage_end || undefined}
                  onChange={(event) => update({ until: event.target.value || null })}
                />
              </label>
              <SiteFilter
                calculation={calculation}
                selected={params.getAll('site')}
                onChange={(v) => update({ site: v })}
              />
              <MultiSelectFilter
                label="Familia"
                emptyLabel="Todas las familias"
                options={metadata.families.map((value) => ({ value, label: value }))}
                selected={families}
                onChange={(values) => update({ family: values })}
              />
              <label className="search-field">
                <span>Buscar bus</span>
                <div className="search-input">
                  <Search size={17} aria-hidden="true" />
                  <input
                    value={search}
                    maxLength={100}
                    onChange={(event) => setSearch(event.target.value)}
                    placeholder="Padrón o familia…"
                    title={searchHint}
                  />
                </div>
              </label>
              <button
                className="text-button"
                disabled={
                  !params.getAll('site').length && !until && !families.length && !query && !offset
                }
                onClick={() => {
                  setSearch('');
                  update({ site: null, until: null, family: null, query: null });
                }}
              >
                Limpiar
              </button>
            </FilterToolbar>
          </div>
          {!liquid && (
            <Empty
              title={
                metadata.liquids.length
                  ? 'Selecciona un líquido de esta publicación'
                  : 'No hay componentes configurados como líquidos'
              }
            />
          )}
          {!validDate && (
            <div className="notice" role="alert">
              Selecciona una fecha dentro de la cobertura disponible
              {metadata.coverage_start && metadata.coverage_end
                ? `: ${date(metadata.coverage_start)} – ${date(metadata.coverage_end)}`
                : '.'}
            </div>
          )}
          {ready && (
            <FleetLiquidRanking
              ranking={ranking}
              end={end}
              offset={offset}
              view={view}
              sort={sort}
              blocked={blocked}
              onView={(value) => update({ view: value })}
              onSort={(value) => update({ sort: value === 'asc' ? 'asc' : null })}
              onOpen={(padron) => update({ vehicle: padron }, false, true)}
              onPage={(value) => update({ offset: String(value) })}
            />
          )}
          {padron && ready && !blocked && (
            <LiquidDetail
              key={`${metadata.calculation_id}-${liquid?.id}-${padron}-${end}`}
              padron={padron}
              sites={params.getAll('site')}
              base={base}
              start={selected?.window_start || end}
              onClose={() =>
                update(Object.fromEntries(detailKeys.map((key) => [key, null])), false)
              }
              row={selected}
              component={liquid?.component}
              state={detailState}
              onStateChange={detailChange}
              returnFocusId={selected ? 'liquid-bus-' + encodeURIComponent(padron) : undefined}
              onRecent={() => {
                update(
                  {
                    liquidView: 'recent',
                    recentVehicle: padron,
                    recentDay: null,
                    ...Object.fromEntries(detailKeys.map((key) => [key, null])),
                  },
                  false,
                  true,
                );
                window.requestAnimationFrame(() =>
                  document.getElementById('liquid-recent-view')?.focus(),
                );
              }}
            />
          )}
        </>
      )}
    </section>
  );
}
