import { useEffect, useState } from 'react';
import {
  useQuery,
  useQueryClient,
  type QueryClient,
  type UseQueryResult,
} from '@tanstack/react-query';
import { Droplets, RefreshCw } from 'lucide-react';
import { appApi, date } from './api';
import { useLocation, useQueryDraft, useViewActive } from './navigation';
import { queryParams, sameReadScope, type ViewQueryPatch } from './queryFilters';
import { usePublicationState } from './publicationState';
import { Empty, ErrorBox } from './ui';
import { FleetLiquidFilters } from './FleetLiquidFilters';
import { FleetLiquidDetail, FleetLiquidRecent } from './FleetLiquidPanels';
import { liquidOffset, updateLiquidQuery } from './fleetLiquidNavigation';
import { readLiquidDate } from './liquidEvidence';
import { defaultFleetLiquid, liquidPublicationFilters } from './liquidPublicationFilters';
import { FleetLiquidRanking } from './FleetLiquidRanking';
import type { LiquidOptions, LiquidRanking } from './liquidConsumptionApi';
import './styles/fleet-liquids.css';

function applySearch(value: string) {
  updateLiquidQuery({ query: value || null });
}

const optionsPath = '/ficha/consumo-liquidos/opciones';

type Liquid = LiquidOptions['liquids'][number];

function readFleetLiquidScope(params: URLSearchParams) {
  const text = (key: string) => params.get(key) || '';
  return {
    calculation: text('liquidCalculation'),
    liquidId: text('liquid'),
    recent: params.get('liquidView') === 'recent',
    until: text('until'),
    sites: params.getAll('site'),
    families: params.getAll('family').filter(Boolean),
    view: params.get('view') === 'review' ? 'review' : 'comparable',
    sort: params.get('sort') === 'asc' ? 'asc' : 'desc',
    offset: liquidOffset(params.get('offset')),
    query: text('query'),
    padron: text('vehicle'),
  } as const;
}

type FleetLiquidScope = ReturnType<typeof readFleetLiquidScope>;

function selectedLiquid(metadata: LiquidOptions | undefined, id: string) {
  if (id) return metadata?.liquids.find((item) => item.id === id);
  return defaultFleetLiquid(metadata?.liquids);
}

function initializeLiquidLocation(
  client: QueryClient,
  metadata: LiquidOptions | undefined,
  calculation: string,
  requestedLiquid: string,
  selectedId: string | undefined,
  updatedAt: number,
) {
  if (!metadata) return;
  const patch: ViewQueryPatch = {};
  if (!calculation && metadata.calculation_id) {
    client.setQueryData(['liquid-options', 'fleet', metadata.calculation_id], metadata, {
      updatedAt,
    });
    patch.liquidCalculation = metadata.calculation_id;
  }
  if (!requestedLiquid && selectedId) patch.liquid = selectedId;
  if (Object.keys(patch).length) updateLiquidQuery(patch, false);
}

function useFleetLiquidOptions(calculation: string, liquidId: string) {
  const client = useQueryClient();
  const options = useQuery({
    queryKey: ['liquid-options', 'fleet', calculation],
    staleTime: Infinity,
    retry: false,
    queryFn: ({ signal }) =>
      appApi<LiquidOptions>(
        optionsPath + (calculation ? '?' + queryParams({ calculation_id: calculation }) : ''),
        { signal },
      ),
  });
  const metadata = options.data;
  const liquid = selectedLiquid(metadata, liquidId);
  const selectedId = liquid?.id;
  const { dataUpdatedAt } = options;
  useEffect(() => {
    initializeLiquidLocation(client, metadata, calculation, liquidId, selectedId, dataUpdatedAt);
  }, [metadata, calculation, liquidId, selectedId, client, dataUpdatedAt]);
  return { options, liquid };
}

function fleetLiquidRead(scope: FleetLiquidScope, metadata?: LiquidOptions, liquid?: Liquid) {
  const { end, validDate } = readLiquidDate(scope.until, metadata);
  const ready = Boolean(metadata?.available && liquid && validDate);
  const base = {
    calculation_id: metadata?.calculation_id || '',
    liquid_id: liquid?.id || '',
    unit: 'GLN',
    date_to: end,
  };
  return { end, validDate, ready, base };
}

function useFleetLiquidRanking(
  scope: FleetLiquidScope,
  base: Record<string, string>,
  enabled: boolean,
) {
  const { sites, families, view, sort, query, offset } = scope;
  const request = queryParams({
    ...base,
    site: sites,
    family: families,
    view,
    sort: view === 'comparable' && sort === 'asc' ? sort : '',
    query,
    offset: String(offset),
    limit: '25',
  }).toString();
  return useQuery<LiquidRanking>({
    queryKey: ['liquid-ranking', 'fleet', request],
    enabled,
    staleTime: Infinity,
    retry: false,
    placeholderData: (previous, previousQuery) =>
      sameReadScope(previousQuery?.queryKey.at(-1), request) ? previous : undefined,
    queryFn: ({ signal }) =>
      appApi<LiquidRanking>('/ficha/consumo-liquidos/ranking?' + request, { signal }),
  });
}

async function applyFleetLiquidRefresh(
  next: LiquidOptions,
  client: QueryClient,
  rankingReady: boolean,
  refetchRanking: () => Promise<unknown>,
  isActive: () => boolean,
) {
  if (!isActive()) return;
  if (next.calculation_id)
    client.setQueryData(['liquid-options', 'fleet', next.calculation_id], next);
  const current = new URLSearchParams(window.location.search);
  const pinned = current.get('liquidCalculation') || '';
  if (next.calculation_id !== pinned) {
    updateLiquidQuery(liquidPublicationFilters(next, current));
    return;
  }
  if (current.get('liquidView') === 'recent') {
    await client.invalidateQueries({ queryKey: ['liquid-recent', pinned] });
    return;
  }
  if (rankingReady) await refetchRanking();
  if (isActive()) updateLiquidQuery({ offset: null });
}

function useFleetLiquidRefresh(ready: boolean, refetchRanking: () => Promise<unknown>) {
  const active = useViewActive();
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const client = useQueryClient();
  async function refresh() {
    setRefreshing(true);
    setError(null);
    try {
      const next = await appApi<LiquidOptions>(optionsPath);
      await applyFleetLiquidRefresh(next, client, ready, refetchRanking, () => active.current);
    } catch (error) {
      setError(error as Error);
    } finally {
      setRefreshing(false);
    }
  }
  return { refreshing, error, refresh };
}

type FleetLiquidRefresh = ReturnType<typeof useFleetLiquidRefresh>;

function FleetLiquidHeader({
  recent,
  waiting,
  control,
}: {
  recent: boolean;
  waiting: boolean;
  control: FleetLiquidRefresh;
}) {
  const { refreshing, refresh } = control;
  return (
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
        disabled={refreshing || waiting}
      >
        <RefreshCw size={17} className={refreshing ? 'spin' : ''} /> Actualizar datos
      </button>
    </header>
  );
}

function FleetLiquidReadStatus({
  calculation,
  options,
  control,
}: {
  calculation: string;
  options: UseQueryResult<LiquidOptions>;
  control: FleetLiquidRefresh;
}) {
  const publication = usePublicationState();
  const latest = publication.data?.publications?.preventive_status?.calculation_id;
  return (
    <>
      {calculation && latest && latest !== calculation && (
        <div className="notice">
          Hay una publicación más reciente. Pulsa Actualizar datos para consultarla.
        </div>
      )}
      <FleetLiquidOptionsStatus options={options} control={control} />
    </>
  );
}

function FleetLiquidOptionsStatus({
  options,
  control,
}: {
  options: UseQueryResult<LiquidOptions>;
  control: FleetLiquidRefresh;
}) {
  return (
    <>
      {control.error && <ErrorBox error={control.error} retry={() => void control.refresh()} />}
      {options.error && <ErrorBox error={options.error} retry={() => void options.refetch()} />}
      {options.isPending && <Empty title="Consultando líquidos…" />}
      {options.data && !options.data.available && <Empty title="Pendiente de cálculo" />}
    </>
  );
}

function FleetLiquidTabs({ recent }: { recent: boolean }) {
  return (
    <div
      className="liquid-tabs fleet-liquid-view-tabs"
      role="group"
      aria-label="Período de comparación"
    >
      <button
        type="button"
        aria-pressed={!recent}
        onClick={() => updateLiquidQuery({ liquidView: null }, false, true)}
      >
        Últimos 15.000 km
      </button>
      <button
        type="button"
        id="liquid-recent-view"
        aria-pressed={recent}
        onClick={() =>
          updateLiquidQuery(
            { liquidView: 'recent', recentVehicle: null, recentDay: null },
            false,
            true,
          )
        }
      >
        Salidas recientes
      </button>
    </div>
  );
}

function FleetLiquidFiltersNotice({
  metadata,
  liquid,
  validDate,
}: {
  metadata: LiquidOptions;
  liquid?: Liquid;
  validDate: boolean;
}) {
  return (
    <>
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
    </>
  );
}

type OverviewProps = {
  params: URLSearchParams;
  scope: FleetLiquidScope;
  metadata: LiquidOptions;
  optionsPending: boolean;
  search: string;
  onSearch: (value: string) => void;
  liquid?: Liquid;
  read: ReturnType<typeof fleetLiquidRead>;
  ranking: UseQueryResult<LiquidRanking>;
};

function FleetLiquidSelected({
  params,
  scope,
  metadata,
  liquid,
  read,
  ranking,
  blocked,
}: Pick<OverviewProps, 'params' | 'scope' | 'metadata' | 'liquid' | 'read' | 'ranking'> & {
  blocked: boolean;
}) {
  const { padron, sites } = scope;
  const { base, end, ready } = read;
  if (!padron || !ready || blocked) return null;
  const row = ranking.data?.items.find((item) => item.padron === padron);
  return (
    <FleetLiquidDetail
      key={`${metadata.calculation_id}-${liquid?.id}-${padron}-${end}`}
      params={params}
      padron={padron}
      sites={sites}
      base={base}
      end={end}
      row={row}
      component={liquid?.component}
    />
  );
}

function FleetLiquidsOverview({
  scope,
  metadata,
  liquid,
  read,
  ranking,
  optionsPending,
  params,
  search,
  onSearch,
}: OverviewProps) {
  const { calculation, until, sites, families, query, offset, sort, view } = scope;
  const { end, validDate, ready } = read;
  const blocked = ranking.isPlaceholderData || ranking.isError || optionsPending || !ready;
  return (
    <>
      <FleetLiquidFilters
        metadata={metadata}
        calculation={calculation}
        liquid={liquid?.id || ''}
        until={until}
        end={end}
        sites={sites}
        families={families}
        search={search}
        onSearch={onSearch}
        canClear={[sites.length, until, families.length, query, offset].some(Boolean)}
      />
      <FleetLiquidFiltersNotice metadata={metadata} liquid={liquid} validDate={validDate} />
      {ready && (
        <FleetLiquidRanking
          ranking={ranking}
          end={end}
          offset={offset}
          view={view}
          sort={sort}
          blocked={blocked}
          onView={(value) => updateLiquidQuery({ view: value })}
          onSort={(value) => updateLiquidQuery({ sort: value === 'asc' ? 'asc' : null })}
          onOpen={(padron) => updateLiquidQuery({ vehicle: padron }, false, true)}
          onPage={(value) => updateLiquidQuery({ offset: String(value) })}
        />
      )}
      <FleetLiquidSelected
        params={params}
        scope={scope}
        metadata={metadata}
        liquid={liquid}
        read={read}
        ranking={ranking}
        blocked={blocked}
      />
    </>
  );
}

export default function FleetLiquids() {
  const params = new URL(useLocation(), window.location.origin).searchParams;
  const scope = readFleetLiquidScope(params);
  const { calculation, recent } = scope;
  const [search, onSearch] = useQueryDraft(scope.query, applySearch);
  const { options, liquid } = useFleetLiquidOptions(calculation, scope.liquidId);
  const metadata = options.data;
  const read = fleetLiquidRead(scope, metadata, liquid);
  const ranking = useFleetLiquidRanking(scope, read.base, read.ready && !recent);
  const control = useFleetLiquidRefresh(read.ready, ranking.refetch);
  return (
    <section className="fleet-liquids" aria-label="Consumo de líquidos">
      <FleetLiquidHeader
        recent={recent}
        control={control}
        waiting={options.isFetching || ranking.isFetching}
      />
      <FleetLiquidReadStatus calculation={calculation} options={options} control={control} />
      {metadata?.available && (
        <>
          <FleetLiquidTabs recent={recent} />
          {recent ? (
            <FleetLiquidRecent metadata={metadata} liquidId={liquid?.id || ''} params={params} />
          ) : (
            <FleetLiquidsOverview
              params={params}
              scope={scope}
              metadata={metadata}
              optionsPending={options.isFetching}
              liquid={liquid}
              read={read}
              ranking={ranking}
              search={search}
              onSearch={onSearch}
            />
          )}
        </>
      )}
    </section>
  );
}
