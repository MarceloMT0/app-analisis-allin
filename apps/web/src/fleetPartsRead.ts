import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { appApi, type FichaComponentDetail, type FichaComponentPanel } from './api';
import { navigate, useViewActive } from './navigation';
import { usePublicationState } from './publicationState';
import { queryParams, type ViewQueryPatch } from './queryFilters';
import { partsPageSize, type PartsLocation } from './fleetPartsLocation';

const scope = ['fleet-parts'];

function preventiveCalculation(status: ReturnType<typeof usePublicationState>['data']) {
  return status?.publications.preventive_status?.calculation_id;
}

function nonNullPatch(patch: ViewQueryPatch) {
  const result: Record<string, string | readonly string[]> = {};
  for (const [key, value] of Object.entries(patch)) {
    if (value != null) result[key] = value;
  }
  return result;
}

export function updatePartsLocation(patch: ViewQueryPatch, reset = true, push = false) {
  const target = new URL(window.location.href);
  for (const key of Object.keys(patch)) target.searchParams.delete(key);
  for (const [key, value] of queryParams(nonNullPatch(patch)))
    target.searchParams.append(key, value);
  if (reset) {
    target.searchParams.delete('offset');
    target.searchParams.delete('pieceVehicle');
  }
  navigate(target.pathname + target.search, false, !push);
}

function usePartsPanel(filters: PartsLocation) {
  const { selected, calculation, query, systems, offset } = filters;
  return useQuery({
    queryKey: panelKey(filters, calculation),
    enabled: !selected,
    staleTime: Infinity,
    queryFn: ({ signal }) =>
      appApi<FichaComponentPanel>(
        '/ficha/componentes?' +
          queryParams({
            query,
            system: systems,
            offset: String(offset),
            limit: String(partsPageSize),
            search_codes: 'true',
            calculation_id: calculation,
          }),
        { signal },
      ),
    placeholderData: (previous, prior) =>
      prior?.queryKey[2] === calculation ? previous : undefined,
  });
}

function usePartsDetail(filters: PartsLocation) {
  const { selected, calculation, component, system, family, state, code, offset } = filters;
  return useQuery({
    queryKey: detailKey(filters, calculation),
    enabled: selected && Boolean(component),
    staleTime: Infinity,
    queryFn: ({ signal }) =>
      appApi<FichaComponentDetail>(
        '/ficha/componentes/detalle?' +
          queryParams({
            component,
            system,
            code,
            family,
            state,
            offset: String(offset),
            limit: String(partsPageSize),
            calculation_id: calculation,
          }),
        { signal },
      ),
    placeholderData: (previous, prior) =>
      prior?.queryKey[2] === calculation ? previous : undefined,
  });
}

export function usePartsSearch({ query, selected }: PartsLocation) {
  const [search, setSearch] = useState(query);
  useEffect(() => setSearch(query), [query]);
  useEffect(() => {
    if (selected || search === query) return;
    const timer = setTimeout(() => updatePartsLocation({ query: search }), 250);
    return () => clearTimeout(timer);
  }, [search, query, selected]);
  return [search, setSearch] as const;
}

function usePartsPublication(calculation: string, isFetching: boolean) {
  const active = useViewActive();
  const client = useQueryClient();
  const publication = usePublicationState();
  const latest = preventiveCalculation(publication.data);
  const newer = Boolean(calculation && latest && latest !== calculation);
  const [refreshing, setRefreshing] = useState(false);

  async function refresh() {
    setRefreshing(true);
    try {
      const status = await publication.refetch();
      const id = preventiveCalculation(status.data);
      if (!active.current) return;
      if (id && id !== calculation) updatePartsLocation({ partsCalculation: id });
      else await client.invalidateQueries({ queryKey: scope });
    } finally {
      setRefreshing(false);
    }
  }

  return { newer, refreshing, blocked: refreshing || isFetching, refresh };
}

function panelKey({ query, systems, offset }: PartsLocation, calculation: string) {
  return [...scope, 'index', calculation, query, systems, offset];
}

function detailKey(
  { component, system, family, state, code, offset }: PartsLocation,
  calculation: string,
) {
  return [...scope, 'detail', calculation, component, system, family, state, code, offset];
}

function usePinPartsPublication(
  filters: PartsLocation,
  data: FichaComponentDetail | FichaComponentPanel | undefined,
  isPlaceholderData: boolean,
) {
  const { selected, calculation } = filters;
  const client = useQueryClient();
  const readCalculation = data?.calculation_id;

  useEffect(() => {
    if (calculation || !readCalculation || isPlaceholderData) return;
    const key = selected ? detailKey : panelKey;
    client.setQueryData(key(filters, readCalculation), data);
    updatePartsLocation({ partsCalculation: readCalculation }, false);
  }, [calculation, readCalculation, isPlaceholderData]);
}

export function usePartsRead(filters: PartsLocation, searching: boolean) {
  const { selected, calculation } = filters;
  const panel = usePartsPanel(filters);
  const detail = usePartsDetail(filters);
  const result = selected ? detail : panel;
  const { isFetching, isPlaceholderData } = result;
  usePinPartsPublication(filters, result.data, isPlaceholderData);
  const busy = isFetching || isPlaceholderData || (!selected && searching);
  const publication = usePartsPublication(calculation, isFetching);
  return { panel: panel.data, detail: detail.data, result, busy, publication };
}
