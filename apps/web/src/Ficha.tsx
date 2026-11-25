import { lazy, Suspense } from 'react';
import { FichaVehicleLanding } from './FichaVehicleLanding';
import { FichaVehicleList } from './FichaVehicleList';
import { fichaVehicleLocation } from './fichaVehicleQueries';
import { navigate, resolveRoute, useLocation } from './navigation';
import { queryParams } from './queryFilters';
import { Empty } from './ui';

const FleetVehicle = lazy(() => import('./FleetVehicle'));
const FleetParts = lazy(() => import('./FleetParts'));
const FleetCritical = lazy(() => import('./FleetCritical'));
const FleetLiquids = lazy(() => import('./FleetLiquids'));
const MaintenanceWork = lazy(() => import('./MaintenanceWork'));
const MaintenanceCampaigns = lazy(() => import('./MaintenanceCampaigns'));

export function Ficha() {
  const route = resolveRoute(useLocation());
  const path = window.location.pathname;
  const content =
    path === '/app/mantenimiento/trabajos' ? (
      <MaintenanceWork />
    ) : path === '/app/mantenimiento/campanas' ? (
      <MaintenanceCampaigns />
    ) : route.view?.[0] === 'consumo-liquidos' ? (
      <FleetLiquids />
    ) : route.view?.[0] === 'componentes-criticos' ? (
      <FleetCritical />
    ) : route.view?.[0] === 'componentes' ? (
      <FleetParts />
    ) : (
      <FichaVehicles route={route} />
    );
  return <Suspense fallback={<Empty title="Cargando vista…" />}>{content}</Suspense>;
}

type FichaRoute = ReturnType<typeof resolveRoute>;

function selectFichaVehicle(route: FichaRoute, padron: string | null) {
  if (route.area?.id === 'flota') {
    navigate(fichaVehicleLocation(route.base, window.location.search, padron), false);
    return;
  }
  navigate(
    padron
      ? `${route.base}/${encodeURIComponent(padron)}${window.location.search}`
      : `${route.base}?${queryParams({ ...Object.fromEntries(route.params), lista: '1' })}`,
  );
}

function FichaVehicles({ route }: { route: FichaRoute }) {
  const onList = () => selectFichaVehicle(route, null);
  if (route.entity && route.area?.id === 'flota')
    return <FleetVehicle key={route.entity} padron={route.entity} onBack={onList} />;
  if (route.params.get('lista') === '1')
    return <FichaVehicleList onOpen={(padron) => selectFichaVehicle(route, padron)} />;
  return (
    <FichaVehicleLanding
      base={route.base}
      query={route.params.get('query') ?? ''}
      enabled={!route.entity}
      onList={onList}
    />
  );
}
