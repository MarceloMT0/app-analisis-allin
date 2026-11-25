import { useQuery } from '@tanstack/react-query';
import { api, type MaintenancePlan } from './api';

export function matchedMaintenancePlan(
  data: MaintenancePlan | undefined,
  padron: string,
  requested: string,
) {
  if (!data || data.padron !== padron || !data.maintenance_type) return undefined;
  return requested && data.maintenance_type !== requested ? undefined : data;
}

export function useMaintenanceOperationPlan(padron: string, requested: string) {
  return useQuery({
    queryKey: ['maintenance-plan', padron, requested],
    queryFn: ({ signal }) => {
      const search = requested ? `?maintenance_type=${encodeURIComponent(requested)}` : '';
      return api<MaintenancePlan>(
        `/padrones/${encodeURIComponent(padron)}/plan-mantenimiento${search}`,
        {
          signal,
        },
      );
    },
    enabled: Boolean(padron),
    retry: false,
    staleTime: 60_000,
  });
}
