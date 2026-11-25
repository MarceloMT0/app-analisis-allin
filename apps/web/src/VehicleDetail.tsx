import { useQuery } from '@tanstack/react-query';
import { ArrowUpRight, Bell, History, Wrench } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { api, type Alert, type Detail, type Maintenance, type MPStatus } from './api';
import { AlertList } from './views';
import { Empty, ErrorBox, Modal } from './ui';
import { MaintenanceForm, MaintenanceTransition } from './Operations';
import { NextMaintenancePackage } from './NextMaintenancePackage';
import { MaintenanceHistory } from './VehicleMaintenanceHistory';
import { VehicleMaintenanceOverview } from './VehicleMaintenanceOverview';
import { useVehicleProjectedProducts, VehicleProjectedProducts } from './VehicleProjectedProducts';
import { useDetailQuery, useLocation } from './navigation';
import { PartsLink } from './FleetPartsNavigation';
import './styles/vehicle-detail-modal.css';

const tabs = [
  { id: 'package', label: 'Próximo MP', icon: Wrench },
  { id: 'history', label: 'Historial', icon: History },
  { id: 'alerts', label: 'Alertas', icon: Bell },
] as const;
type Tab = (typeof tabs)[number]['id'];
type VehicleTransition = { item: Maintenance; target: MPStatus };
type SaveNotice = (message: string) => void;

function useVehicleDetailTab(location: string) {
  const contextual = new URL(location, window.location.origin).pathname.startsWith(
    '/app/mantenimiento/programacion',
  );
  const [localTab, setLocalTab] = useState<Tab>('package');
  const [queryTab, setQueryTab] = useDetailQuery<string>(
    'scheduleDetailTab',
    'package',
    contextual,
  );
  const selected = contextual ? tabs.find((tab) => tab.id === queryTab)?.id : undefined;
  return {
    tab: selected || localTab,
    setTab: (value: Tab) => (contextual ? setQueryTab(value) : setLocalTab(value)),
  };
}

function useScheduledVehicle(padron: string, calculationId: string | null) {
  return useQuery({
    queryKey: ['detail', padron, calculationId],
    queryFn: ({ signal }) => {
      const params = calculationId ? `?calculation_id=${encodeURIComponent(calculationId)}` : '';
      return api<Detail>(`/padrones/${encodeURIComponent(padron)}${params}`, { signal });
    },
  });
}

function useScheduledVehicleAlerts(padron: string, tab: Tab) {
  return useQuery({
    queryKey: ['alerts', padron],
    queryFn: ({ signal }) =>
      api<Alert[]>(`/padrones/${encodeURIComponent(padron)}/alertas`, { signal }),
    enabled: tab === 'alerts',
  });
}

type DetailRead = ReturnType<typeof useScheduledVehicle>;
type AlertRead = ReturnType<typeof useScheduledVehicleAlerts>;

function VehicleReadNotice({ detail }: { detail: DetailRead }) {
  if (detail.isPending) return <Empty title="Cargando vehículo…" />;
  if (detail.error) return <ErrorBox error={detail.error} retry={() => void detail.refetch()} />;
  return null;
}

function VehicleDetailTabs({
  tab,
  historyLength,
  onSelect,
}: {
  tab: Tab;
  historyLength: number;
  onSelect: (value: Tab) => void;
}) {
  return (
    <nav className="vehicle-detail-tabs" role="tablist" aria-label="Detalle del padrón">
      {tabs.map(({ id, label, icon: Icon }) => (
        <button key={id} role="tab" aria-selected={tab === id} onClick={() => onSelect(id)}>
          <Icon size={18} />
          {label}
          {id === 'history' && <span>{historyLength}</span>}
        </button>
      ))}
    </nav>
  );
}

function VehicleHistoryPanel({
  items,
  onTransition,
}: {
  items: Detail['maintenance_history'];
  onTransition: (item: Maintenance, target: MPStatus) => void;
}) {
  return (
    <>
      <div className="section-heading">
        <h3>
          <History size={18} /> Historial de mantenimientos
        </h3>
        <span>{items.length} registros</span>
      </div>
      <p className="muted">Los registros de Allin pueden ser posteriores al cálculo mostrado.</p>
      <MaintenanceHistory items={items} onTransition={onTransition} />
    </>
  );
}

function VehicleAlertsPanel({ alerts, onSaved }: { alerts: AlertRead; onSaved: SaveNotice }) {
  return (
    <>
      <div className="section-heading">
        <h3>
          <Bell size={18} /> Alertas de este padrón
        </h3>
      </div>
      {alerts.error ? (
        <ErrorBox error={alerts.error} retry={() => void alerts.refetch()} />
      ) : alerts.isPending ? (
        <Empty title="Cargando alertas…" />
      ) : (
        <AlertList alerts={alerts.data} onSaved={onSaved} />
      )}
    </>
  );
}

function VehicleDetailPanel({
  tab,
  padron,
  data,
  alerts,
  projection,
  onTransition,
  onSaved,
}: {
  tab: Tab;
  padron: string;
  data: Detail;
  alerts: AlertRead;
  projection: ReactNode;
  onTransition: (item: Maintenance, target: MPStatus) => void;
  onSaved: SaveNotice;
}) {
  if (tab === 'history')
    return <VehicleHistoryPanel items={data.maintenance_history} onTransition={onTransition} />;
  if (tab === 'alerts') return <VehicleAlertsPanel alerts={alerts} onSaved={onSaved} />;
  return (
    <>
      {projection}
      <NextMaintenancePackage data={data.next_maintenance_package} padron={padron} />
    </>
  );
}

function vehicleFleetHref(padron: string, calculationId: string | null, location: string) {
  const params = new URLSearchParams({
    ...(calculationId ? { vehicleCalculation: calculationId } : {}),
    scheduleReturn: location,
  });
  return `/app/flota/vehiculos/${encodeURIComponent(padron)}?${params}`;
}

export function VehicleDetail({
  padron,
  calculationId,
  busy,
  showProjectionSelection = false,
  onClose,
  onSaved,
}: {
  padron: string;
  calculationId: string | null;
  busy: boolean;
  showProjectionSelection?: boolean;
  onClose: () => void;
  onSaved: SaveNotice;
}) {
  const location = useLocation();
  const { tab, setTab } = useVehicleDetailTab(location);
  const detail = useScheduledVehicle(padron, calculationId);
  const alerts = useScheduledVehicleAlerts(padron, tab);
  const projection = useVehicleProjectedProducts(
    padron,
    calculationId,
    showProjectionSelection && tab === 'package',
  );
  const [register, setRegister] = useState(false);
  const [transition, setTransition] = useState<VehicleTransition | null>(null);
  const { data } = detail;
  return (
    <>
      <Modal
        open
        wide
        closeOnOutside
        className="maintenance-vehicle-modal"
        title={`Padrón ${padron}`}
        description={data?.vehicle.family || 'Consultando información del vehículo'}
        onClose={onClose}
      >
        <VehicleReadNotice detail={detail} />
        {data && (
          <div className="detail-body vehicle-detail-layout">
            <VehicleMaintenanceOverview
              detail={data}
              busy={busy}
              register={() => setRegister(true)}
            />
            <VehicleDetailTabs
              tab={tab}
              historyLength={data.maintenance_history.length}
              onSelect={setTab}
            />
            <section className="vehicle-detail-tabpanel" role="tabpanel" key={tab}>
              <VehicleDetailPanel
                tab={tab}
                padron={padron}
                data={data}
                alerts={alerts}
                projection={
                  showProjectionSelection && (
                    <VehicleProjectedProducts
                      calculationId={calculationId}
                      projection={projection}
                    />
                  )
                }
                onTransition={(item, target) => setTransition({ item, target })}
                onSaved={onSaved}
              />
            </section>
            <PartsLink
              className="text-button"
              href={vehicleFleetHref(padron, calculationId, location)}
            >
              Abrir ficha del bus <ArrowUpRight size={16} />
            </PartsLink>
          </div>
        )}
      </Modal>
      {register && (
        <MaintenanceForm padron={padron} onClose={() => setRegister(false)} onSaved={onSaved} />
      )}
      {transition && (
        <MaintenanceTransition
          {...transition}
          onClose={() => setTransition(null)}
          onSaved={onSaved}
        />
      )}
    </>
  );
}
