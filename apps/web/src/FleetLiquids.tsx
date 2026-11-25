import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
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
import { FleetLiquidRanking } from './FleetLiquidRanking';
import type { LiquidOptions, LiquidRanking } from './liquidConsumptionApi';
import './styles/fleet-liquids.css';

function applySearch(value: string) {
  updateLiquidQuery({ query: value || null });
}

export default function FleetLiquids() {
  const active = useViewActive();
  const location = useLocation(),
    params = new URL(location, window.location.origin).searchParams;
  const calculation = params.get('liquidCalculation') || '',
    liquidId = params.get('liquid') || '',
    recent = params.get('liquidView') === 'recent',
    until = params.get('until') || '',
    sites = params.getAll('site'),
    families = params.getAll('family').filter(Boolean),
    view = params.get('view') === 'review' ? 'review' : 'comparable',
    sort = params.get('sort') === 'asc' ? 'asc' : 'desc',
    offset = liquidOffset(params.get('offset')),
    query = params.get('query') || '',
    padron = params.get('vehicle') || '';
  const [search, setSearch] = useQueryDraft(query, applySearch);
  const [refreshing, setRefreshing] = useState(false),
    [refreshError, setRefreshError] = useState<Error | null>(null);
  const client = useQueryClient();
  const publication = usePublicationState();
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
    const patch: ViewQueryPatch = {};
    if (!calculation && metadata.calculation_id) {
      client.setQueryData(['liquid-options', 'fleet', metadata.calculation_id], metadata, {
        updatedAt: options.dataUpdatedAt,
      });
      patch.liquidCalculation = metadata.calculation_id;
    }
    if (!liquidId && liquid) patch.liquid = liquid.id;
    if (Object.keys(patch).length) updateLiquidQuery(patch, false);
  }, [metadata, calculation, liquidId, liquid?.id, client, options.dataUpdatedAt]);
  const { end, validDate } = readLiquidDate(until, metadata);
  const ready = Boolean(metadata?.available && liquid && validDate);
  const base = {
    calculation_id: metadata?.calculation_id || '',
    liquid_id: liquid?.id || '',
    unit: 'GLN',
    date_to: end,
  };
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
          if (active.current) updateLiquidQuery({ offset: null });
        }
      } else
        updateLiquidQuery({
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
      )}
      {metadata?.available && recent && (
        <FleetLiquidRecent metadata={metadata} liquidId={liquid?.id || ''} params={params} />
      )}
      {metadata?.available && !recent && (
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
            onSearch={setSearch}
            canClear={[sites.length, until, families.length, query, offset].some(Boolean)}
          />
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
              onView={(value) => updateLiquidQuery({ view: value })}
              onSort={(value) => updateLiquidQuery({ sort: value === 'asc' ? 'asc' : null })}
              onOpen={(padron) => updateLiquidQuery({ vehicle: padron }, false, true)}
              onPage={(value) => updateLiquidQuery({ offset: String(value) })}
            />
          )}
          {padron && ready && !blocked && (
            <FleetLiquidDetail
              key={`${metadata.calculation_id}-${liquid?.id}-${padron}-${end}`}
              params={params}
              padron={padron}
              sites={sites}
              base={base}
              end={end}
              row={selected}
              component={liquid?.component}
            />
          )}
        </>
      )}
    </section>
  );
}
