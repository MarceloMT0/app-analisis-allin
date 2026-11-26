import { BusFront, CalendarClock, Package, Plus, RefreshCw } from 'lucide-react';
import type { ReactNode } from 'react';
import { ScheduleBuses } from './MaintenanceScheduleBuses';
import { useMaintenanceSchedule } from './MaintenanceScheduleRead';
import type { ScheduleTab } from './MaintenanceScheduleState';
import './styles/maintenance-schedule.css';

function ScheduleHeading({
  onRefresh,
  onRegister,
  refreshing,
  tab,
}: {
  onRefresh: () => void;
  onRegister: () => void;
  refreshing: boolean;
  tab: ScheduleTab;
}) {
  return (
    <header className="page-heading">
      <div className="page-title-group">
        <span className="page-title-icon">
          <CalendarClock />
        </span>
        <div>
          <h1>Programación de mantenimiento</h1>
          <p>Consulta los próximos MP y los repuestos previstos para la flota.</p>
        </div>
      </div>
      <div className="header-actions">
        <button className="button secondary" onClick={onRefresh} disabled={refreshing}>
          <RefreshCw size={17} /> Actualizar datos
        </button>
        {tab === 'buses' && (
          <button className="button primary" onClick={onRegister}>
            <Plus size={17} /> Registrar MP
          </button>
        )}
      </div>
    </header>
  );
}

const scheduleTabs = [
  { tab: 'buses', label: 'Buses', Icon: BusFront },
  { tab: 'demand', label: 'Demanda de repuestos', Icon: Package },
] as const;

function ScheduleTabs({
  selected,
  onSelect,
}: {
  selected: ScheduleTab;
  onSelect: (tab: ScheduleTab) => void;
}) {
  return (
    <nav className="schedule-area-tabs" aria-label="Vistas de programación">
      {scheduleTabs.map(({ tab, label, Icon }) => (
        <button
          key={tab}
          className={selected === tab ? 'selected' : ''}
          aria-pressed={selected === tab}
          onClick={() => onSelect(tab)}
        >
          <Icon size={19} aria-hidden="true" /> {label}
        </button>
      ))}
    </nav>
  );
}

export function MaintenanceSchedule({
  preview,
  onSelect,
  onRegister,
  children,
}: {
  preview: boolean;
  onSelect: (padron: string, calculation: string) => void;
  onRegister: () => void;
  children?: ReactNode;
}) {
  const schedule = useMaintenanceSchedule(preview);
  return (
    <section className="maintenance-workspace">
      <ScheduleHeading
        onRefresh={schedule.refresh}
        onRegister={onRegister}
        refreshing={schedule.panel.isFetching || schedule.searchPending}
        tab={schedule.tab}
      />
      <section className="schedule-section" aria-label="Consulta de programación">
        <ScheduleTabs selected={schedule.tab} onSelect={schedule.setTab} />
        {schedule.newer && (
          <div className="notice" role="status">
            Hay una publicación más reciente.{' '}
            <button className="text-button" onClick={schedule.adopt}>
              Actualizar datos
            </button>
          </div>
        )}
        {schedule.tab === 'buses' ? (
          <ScheduleBuses schedule={schedule} preview={preview} onSelect={onSelect} />
        ) : (
          <section className="schedule-preview">{children}</section>
        )}
      </section>
    </section>
  );
}
