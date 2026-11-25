import { useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { appApi, type FichaPanel } from './api';
import { findInitialFichaVehicle } from './fichaVehicleQueries';
import { navigate } from './navigation';
import { queryParams } from './queryFilters';
import { Empty, ErrorBox } from './ui';

function rememberedPadron() {
  try {
    return sessionStorage.getItem('allin.ficha.last-padron') || '';
  } catch {
    return '';
  }
}

async function readFirstPadron(query: string, signal: AbortSignal) {
  const params = queryParams({ query, limit: '1' });
  const found = await appApi<FichaPanel>(`/ficha/padrones?${params}`, { signal });
  return found.items[0]?.padron ?? null;
}

export function FichaVehicleLanding({
  base,
  query,
  enabled,
  onList,
}: {
  base: string;
  query: string;
  enabled: boolean;
  onList: () => void;
}) {
  const explicit = query.trim();
  const requested = explicit || rememberedPadron();
  const initial = useQuery({
    queryKey: ['ficha', 'initial-vehicle', requested, Boolean(explicit)],
    enabled,
    queryFn: ({ signal }) =>
      findInitialFichaVehicle(requested, Boolean(explicit), (value) =>
        readFirstPadron(value, signal),
      ),
  });
  useEffect(() => {
    if (!enabled || !initial.data) return;
    navigate(`${base}/${encodeURIComponent(initial.data)}${window.location.search}`, false, true);
  }, [base, enabled, initial.data]);

  if (initial.error) return <ErrorBox error={initial.error} retry={() => void initial.refetch()} />;
  if (initial.isPending || initial.data) return <Empty title="Abriendo ficha del vehículo…" />;
  return (
    <Empty title="No encontramos vehículos">
      <button className="text-button" onClick={onList}>
        Ver lista de vehículos
      </button>
    </Empty>
  );
}
