import { useQuery } from '@tanstack/react-query';
import { appApi } from './api';
import type { RecordRow } from './Interventions';
import { useMaintenanceSearch } from './MaintenanceSearch';
import { navigate, useLocation } from './navigation';

import {
  readWorkFilters,
  workRequest,
  type WorkFilters,
  type WorkHistory,
} from './MaintenanceWorkState';

const root = '/ficha/intervenciones';
const workId = /^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}$/i;

export function useMaintenanceWorkAddress() {
  const location = useLocation();
  const filters = readWorkFilters(new URL(location, window.location.origin).searchParams);
  function update(values: Record<string, string>, reset = false, replace = false) {
    const params = new URLSearchParams(window.location.search);
    if (reset) {
      params.delete('workOffset');
      params.delete('work');
    }
    Object.entries(values).forEach(([key, value]) =>
      value ? params.set(key, value) : params.delete(key),
    );
    navigate(window.location.pathname + (params.size ? '?' + params : ''), false, replace);
  }
  return { location, filters, update };
}

export function useMaintenanceWorkHistory(filters: WorkFilters) {
  const [search] = useMaintenanceSearch(filters.query);
  const searchPending = filters.query !== search;
  const request = workRequest(filters, search);
  const history = useQuery({
    queryKey: ['interventions', 'work-list', request],
    queryFn: ({ signal }) => appApi<WorkHistory>(root + '?' + request, { signal }),
    enabled: !searchPending,
  });
  return { history, waiting: searchPending || history.isFetching };
}

export function useMaintenanceWorkDetail(selected: string) {
  const valid = workId.test(selected);
  const detail = useQuery({
    queryKey: ['interventions', 'work-detail', selected],
    queryFn: ({ signal }) => appApi<RecordRow>(root + '/registros/' + selected, { signal }),
    enabled: valid,
  });
  return { detail, valid };
}
