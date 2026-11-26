import { useQuery, type UseQueryResult } from '@tanstack/react-query';
import { appApi } from './api';
import type { Campaign, RecordRow } from './Interventions';
import { maintenancePageOffset } from './MaintenancePageOffset';
import { useMaintenanceSearch } from './MaintenanceSearch';
import { navigate, useLocation } from './navigation';

export const campaignPageSize = 25;
const root = '/ficha/intervenciones';
const uuid = /^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}$/i;
export type CampaignPage<T> = { items: T[]; total: number };
export type CampaignPageRead<T> = UseQueryResult<CampaignPage<T>, Error>;
export type CampaignSummary = {
  id: string;
  name: string;
  component_total: number;
  bus_total: number;
  active_records: number;
  last_performed_on: string | null;
};
export type CampaignDetail = {
  campaign: Campaign;
  bus_total: number;
  active_records: number;
  code_descriptions: Record<string, string>;
};
export type CampaignBus = {
  padron: string;
  component_total: number;
  components_with_record: number;
  components_without_record: number;
  active_records: number;
  last_performed_on: string | null;
};
export type CampaignCoverage = { item: Campaign['items'][number]; record: RecordRow | null };
export type CampaignBusDetail = CampaignBus & { coverage: CampaignCoverage[] };
export type CampaignUpdate = (values: Record<string, string>, replace?: boolean) => void;
const historyStatuses = new Set(['active', 'voided']);

function campaignTab(value: string) {
  if (value === 'history') return 'history';
  return value === 'buses' ? 'buses' : 'definition';
}

function readCampaignRoute(params: URLSearchParams) {
  const get = (name: string) => params.get(name) || '';
  const status = get('campaignHistoryStatus');
  const identity = get('campaign');
  return {
    identity,
    valid: uuid.test(identity),
    tab: campaignTab(get('campaignTab')),
    query: get('campaignQuery'),
    offset: maintenancePageOffset(params.get('campaignOffset')),
    busQuery: get('campaignBusQuery'),
    busOffset: maintenancePageOffset(params.get('campaignBusOffset')),
    historyQuery: get('campaignHistoryQuery'),
    historyOffset: maintenancePageOffset(params.get('campaignHistoryOffset')),
    historyStatus: historyStatuses.has(status) ? status : 'all',
    historyPadron: get('campaignHistoryPadron'),
    expanded: get('campaignBus'),
  };
}
export type CampaignRoute = ReturnType<typeof readCampaignRoute>;

export function useCampaignAddress() {
  const location = useLocation();
  const route = readCampaignRoute(new URL(location, window.location.origin).searchParams);
  function update(values: Record<string, string>, replace = false) {
    const next = new URLSearchParams(window.location.search);
    for (const [key, value] of Object.entries(values)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    navigate('/app/mantenimiento/campanas' + (next.size ? '?' + next : ''), false, replace);
  }
  function openCampaign(id: string) {
    update({
      campaign: id,
      campaignTab: '',
      campaignBus: '',
      campaignHistoryPadron: '',
      campaignBusOffset: '',
      campaignHistoryOffset: '',
    });
  }
  return { location, route, update, openCampaign };
}

function pageParams(query: string, offset: number) {
  return { query, offset: String(offset), limit: String(campaignPageSize) };
}

export function useCampaignList(route: CampaignRoute) {
  const [search] = useMaintenanceSearch(route.query);
  const pending = search !== route.query;
  const list = useQuery({
    queryKey: ['interventions', 'campaign-list', search, route.offset],
    enabled: !route.identity && !pending,
    queryFn: ({ signal }) =>
      appApi<CampaignPage<CampaignSummary>>(
        root + '/campanas/lista?' + new URLSearchParams(pageParams(search, route.offset)),
        { signal },
      ),
  });
  return { list, listBusy: list.isFetching || pending };
}

export function useCampaignDefinition(route: CampaignRoute) {
  return useQuery({
    queryKey: ['interventions', 'campaign-detail', route.identity],
    enabled: route.valid,
    queryFn: ({ signal }) =>
      appApi<CampaignDetail>(root + '/campanas/' + route.identity, { signal }),
  });
}

export function useCampaignBuses(route: CampaignRoute) {
  const [search] = useMaintenanceSearch(route.busQuery);
  const pending = search !== route.busQuery;
  const active = route.valid && route.tab === 'buses';
  const scope = root + '/campanas/' + route.identity + '/buses';
  const buses = useQuery({
    queryKey: ['interventions', 'campaign-buses', route.identity, search, route.busOffset],
    enabled: active && !pending,
    queryFn: ({ signal }) =>
      appApi<CampaignPage<CampaignBus>>(
        scope + '?' + new URLSearchParams(pageParams(search, route.busOffset)),
        { signal },
      ),
  });
  const busDetail = useQuery({
    queryKey: ['interventions', 'campaign-bus', route.identity, route.expanded],
    enabled: active && Boolean(route.expanded),
    queryFn: ({ signal }) =>
      appApi<CampaignBusDetail>(scope + '/' + encodeURIComponent(route.expanded), { signal }),
  });
  return { buses, busDetail, busesBusy: buses.isFetching || pending };
}

export function useCampaignHistory(route: CampaignRoute) {
  const [search] = useMaintenanceSearch(route.historyQuery);
  const pending = search !== route.historyQuery;
  const history = useQuery({
    queryKey: [
      'interventions',
      'campaign-history',
      route.identity,
      search,
      route.historyStatus,
      route.historyPadron,
      route.historyOffset,
    ],
    enabled: route.valid && route.tab === 'history' && !pending,
    queryFn: ({ signal }) =>
      appApi<CampaignPage<RecordRow>>(
        root +
          '?' +
          new URLSearchParams({
            campaign_id: route.identity,
            ...pageParams(search, route.historyOffset),
            padron: route.historyPadron,
            status: route.historyStatus,
          }),
        { signal },
      ),
  });
  return { history, historyBusy: history.isFetching || pending };
}
