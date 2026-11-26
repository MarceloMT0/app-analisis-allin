import { useEffect } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api, type Panel } from './api';
import { updateDetailQuery, useViewState } from './navigation';
import { requestNavigation } from './navigationBlocker';
import { usePublicationState } from './publicationState';
import type { ViewQueryPatch } from './queryFilters';
import { scheduleDemandKey } from './scheduleDemandQuery';
import { useMaintenanceSearch } from './MaintenanceSearch';
import {
  emptyScheduleFilters,
  scheduleAttention,
  scheduleBusQuery,
  schedulePeriod,
  type ScheduleFilters,
  type ScheduleTab,
} from './MaintenanceScheduleState';

function useScheduleFilters(preview: boolean): ScheduleFilters {
  const [query] = useViewState('query', '');
  const [family] = useViewState<string[]>('family', []);
  const [states] = useViewState<string[]>('states', preview ? [] : scheduleAttention);
  const [exactState] = useViewState('state', '');
  const [nextMps] = useViewState<string[]>('nextMps', []);
  const [sort] = useViewState('sort', 'priority');
  const [offset] = useViewState('scheduleOffset', 0);
  const [period] = useViewState('schedulePeriod', 0);
  return {
    query,
    family,
    states,
    exactState,
    nextMps,
    sort,
    offset,
    periodDays: schedulePeriod(period),
  };
}

export function updateScheduleFilters(filters: ViewQueryPatch) {
  updateDetailQuery({ ...filters, offset: null, scheduleOffset: null });
}

export function updateSchedulePage(offset: number) {
  updateDetailQuery({ scheduleOffset: offset ? String(offset) : null, offset: null });
}

function useSchedulePanel(filters: ScheduleFilters, tab: ScheduleTab, calculation: string | null) {
  const [search, setSearch] = useMaintenanceSearch(filters.query);
  const searchPending = search !== filters.query;
  const query = scheduleBusQuery(filters, calculation, search);
  const panel = useQuery({
    queryKey: ['maintenance-schedule', calculation, query],
    queryFn: ({ signal }) => api<Panel>(`/panel?${query}`, { signal }),
    enabled: tab === 'buses' && Boolean(calculation) && !searchPending,
    placeholderData: (previous, previousQuery) =>
      previousQuery?.queryKey[1] === calculation ? previous : undefined,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  return { panel, setSearch, searchPending };
}

function adoptSchedulePublication(fresh: string | null | undefined, current: string | null) {
  if (!fresh || fresh === current) return;
  requestNavigation(() =>
    updateDetailQuery({
      scheduleCalculation: fresh,
      scheduleOffset: null,
      demandProductOffset: null,
      demandUnresolvedOffset: null,
      demandBreakdownOffset: null,
      vehicle: null,
      scheduleDetailTab: null,
      schedulePackageTab: null,
      schedulePart: null,
      demandProduct: null,
    }),
  );
}

type PublicationRead = ReturnType<typeof usePublicationState>;
type PanelRead = ReturnType<typeof useSchedulePanel>['panel'];
function useScheduleRefresh({
  tab,
  fresh,
  pinned,
  calculation,
  publication,
  panel,
}: {
  tab: ScheduleTab;
  fresh: string | null | undefined;
  pinned: string | null;
  calculation: string | null;
  publication: PublicationRead;
  panel: PanelRead;
}) {
  const client = useQueryClient();
  const adopt = () => adoptSchedulePublication(fresh, pinned);
  function refresh() {
    if (!calculation) return void publication.refetch();
    if (fresh && pinned !== fresh) return adopt();
    if (tab === 'buses') return void panel.refetch();
    void client.invalidateQueries({ queryKey: scheduleDemandKey(calculation) });
  }
  return { adopt, refresh };
}

function useSchedulePublication() {
  const publication = usePublicationState();
  const [pinned, setPinned] = useViewState<string | null>('scheduleCalculation', null);
  const fresh = publication.data?.publications.preventive_status?.calculation_id;
  return { publication, pinned, setPinned, fresh, calculation: pinned || fresh || null };
}

export function useMaintenanceSchedule(preview: boolean) {
  const { publication, pinned, setPinned, fresh, calculation } = useSchedulePublication();
  const [tab, setTab] = useViewState<ScheduleTab>('scheduleTab', preview ? 'demand' : 'buses');
  const filters = useScheduleFilters(preview);
  const { panel, setSearch, searchPending } = useSchedulePanel(filters, tab, calculation);
  const available = panel.data?.calculation_id || fresh;
  useEffect(() => {
    if (!pinned && available) setPinned(available);
  }, [pinned, available, setPinned]);
  const refresh = useScheduleRefresh({ tab, fresh, pinned, calculation, publication, panel });

  function clear() {
    setSearch('');
    updateScheduleFilters(emptyScheduleFilters(preview));
  }
  return {
    tab,
    setTab,
    panel,
    searchPending,
    publication,
    calculation,
    filters,
    clear,
    unavailable: !calculation && !publication.isPending,
    newer: Boolean(fresh && pinned && fresh !== pinned),
    ...refresh,
  };
}
