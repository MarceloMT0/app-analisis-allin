import { ChevronRight, Search } from 'lucide-react';
import { date, number, type Panel, type Vehicle } from './api';
import { kilometers } from './distanceFormat';
import { FilterToolbar } from './FilterToolbar';
import { fleetPageCaption, fleetPageState } from './listControls';
import { MultiSelectFilter } from './MultiSelectFilter';
import { updateDetailQuery } from './navigation';
import { searchHint } from './textSearch';
import { Badge, Empty, ErrorBox } from './ui';
import {
  updateScheduleFilters,
  updateSchedulePage,
  type useMaintenanceSchedule,
} from './MaintenanceScheduleRead';
import {
  schedulePageSize,
  scheduleQuickPatch,
  scheduleStatesParameter,
  selectedScheduleFilter,
  type ScheduleFilters,
} from './MaintenanceScheduleState';

const quickFilters = [
  { value: 'attention', label: 'Por atender' },
  { value: '30', label: '30 días', title: 'Incluye pendientes vencidos' },
  { value: '60', label: '60 días', title: 'Incluye pendientes vencidos' },
  { value: '90', label: '90 días', title: 'Incluye pendientes vencidos' },
  { value: 'all', label: 'Todos' },
];

function ScheduleQuickFilters({ selected, preview }: { selected: string; preview: boolean }) {
  return (
    <div className="schedule-quick">
      {quickFilters.map(({ value, label, title }) => (
        <button
          key={value}
          className={selected === value ? 'selected' : ''}
          aria-pressed={selected === value}
          title={title}
          onClick={() => updateScheduleFilters(scheduleQuickPatch(value, preview))}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

function ScheduleExactState({ state }: { state: string }) {
  if (!state) return null;
  return (
    <div role="status">
      Estado: {state}
      <button className="text-button" onClick={() => updateDetailQuery({ state: null })}>
        Quitar estado
      </button>
    </div>
  );
}

function ScheduleBusFilters({
  data,
  filters,
  preview,
  onClear,
}: {
  data: Panel;
  filters: ScheduleFilters;
  preview: boolean;
  onClear: () => void;
}) {
  return (
    <FilterToolbar className="filters">
      <ScheduleExactState state={filters.exactState} />
      <label className="search-label">
        Buscar por padrón o placa
        <div className="input-icon">
          <Search size={17} />
          <input
            aria-label="Buscar por padrón o placa"
            title={searchHint}
            placeholder="Padrón o placa…"
            value={filters.query}
            onChange={(event) => updateScheduleFilters({ query: event.target.value || null })}
          />
        </div>
      </label>
      <MultiSelectFilter
        label="Familia"
        emptyLabel="Todas las familias"
        options={data.families.map((value) => ({ value, label: value }))}
        selected={filters.family}
        onChange={(value) => updateScheduleFilters({ family: value })}
      />
      <MultiSelectFilter
        label="Estado"
        emptyLabel="Todos los estados"
        options={data.state_options}
        selected={filters.exactState ? [] : filters.states}
        onChange={(value) =>
          updateScheduleFilters({ state: null, states: scheduleStatesParameter(value, preview) })
        }
      />
      <MultiSelectFilter
        label="Próximo MP"
        emptyLabel="Todos los MP"
        options={data.next_mps.map((value) => ({ value, label: value }))}
        selected={filters.nextMps}
        onChange={(value) => updateScheduleFilters({ nextMps: value })}
      />
      <label>
        Ordenar por
        <select
          aria-label="Ordenar por"
          value={filters.sort}
          onChange={(event) =>
            updateScheduleFilters({
              sort: event.target.value === 'priority' ? null : event.target.value,
            })
          }
        >
          {data.sort_options.map(({ value, label }) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <button className="text-button" onClick={onClear}>
        Limpiar
      </button>
    </FilterToolbar>
  );
}

function ScheduleDistance({
  remaining,
  special,
}: {
  remaining: number | null;
  special: Vehicle['overdue_special'];
}) {
  if (special) {
    if (special.distance_since_last_mp_km == null) return 'Sin kilometraje del último MP';
    return (
      <>
        <strong>{kilometers(special.distance_since_last_mp_km)} km</strong>
        <small>desde el último MP</small>
      </>
    );
  }
  if (remaining == null) return 'Sin dato';
  if (remaining === 0) return 'Corresponde ahora';
  return (
    <>
      <strong>{kilometers(Math.abs(remaining))} km</strong>
      <small>{remaining < 0 ? 'de exceso' : 'restantes'}</small>
    </>
  );
}

function ScheduleBusRow({ bus, open }: { bus: Vehicle; open: (padron: string) => void }) {
  const select = () => open(bus.padron);
  return (
    <tr
      tabIndex={0}
      role="button"
      aria-label={`Abrir próximo MP del padrón ${bus.padron}`}
      onClick={select}
      onKeyDown={(event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          select();
        }
      }}
    >
      <td>
        <strong>Padrón {bus.padron}</strong>
        <small>{bus.family || 'Sin familia'}</small>
      </td>
      <td>
        <Badge>{bus.preventive_state || 'Sin cálculo'}</Badge>
      </td>
      <td>{bus.next_maintenance_type || '—'}</td>
      <td>
        <ScheduleDistance remaining={bus.remaining_km} special={bus.overdue_special} />
      </td>
      <td>{bus.projected_date ? date(bus.projected_date) : 'Sin estimación'}</td>
      <td>
        <ChevronRight size={19} />
      </td>
    </tr>
  );
}

function ScheduleBusTable({
  buses,
  locked,
  open,
}: {
  buses: Vehicle[];
  locked: boolean;
  open: (padron: string) => void;
}) {
  return (
    <div className="table-scroll" inert={locked}>
      <table className="schedule-table">
        <thead>
          <tr>
            <th>Bus</th>
            <th>Estado</th>
            <th>Próximo MP</th>
            <th>Restante / exceso</th>
            <th>Fecha estimada</th>
            <th aria-label="Abrir" />
          </tr>
        </thead>
        <tbody>
          {buses.map((bus) => (
            <ScheduleBusRow key={bus.padron} bus={bus} open={open} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ScheduleBusPager({
  total,
  offset,
  busy,
}: {
  total: number;
  offset: number;
  busy: boolean;
}) {
  const paging = fleetPageState(total, offset, schedulePageSize, busy);
  return (
    <nav className="pagination" aria-label="Paginación de programación">
      <span>{fleetPageCaption(paging.range, number(total))}</span>
      <button
        className="button"
        disabled={paging.previousDisabled}
        onClick={() => updateSchedulePage(paging.previous)}
      >
        Anterior
      </button>
      <button
        className="button"
        disabled={paging.nextDisabled}
        onClick={() => updateSchedulePage(paging.next)}
      >
        Siguiente
      </button>
    </nav>
  );
}

function ScheduleBusHeading({ data, attention }: { data: Panel; attention: boolean }) {
  return (
    <header className="schedule-section-heading">
      <h2 id="schedule-buses-heading">{attention ? 'Buses por atender' : 'Buses'}</h2>
      <dl className="schedule-counts" aria-label="Resumen de la flota">
        <div className="schedule-attention">
          <dt>por atender</dt>
          <dd>{number(data.attention_total)}</dd>
        </div>
        <div>
          <dt>en la flota</dt>
          <dd>{number(data.fleet_total)}</dd>
        </div>
      </dl>
    </header>
  );
}

type Schedule = ReturnType<typeof useMaintenanceSchedule>;
function ScheduleBusNotice({ schedule }: { schedule: Schedule }) {
  const { publication, panel, unavailable } = schedule;
  if (unavailable)
    return publication.error ? (
      <ErrorBox error={publication.error} retry={() => void publication.refetch()} />
    ) : (
      <Empty title="Pendiente de cálculo" />
    );
  if (panel.error)
    return (
      <div className="schedule-feedback">
        <ErrorBox error={panel.error} retry={() => void panel.refetch()} />
      </div>
    );
  if (!panel.data)
    return (
      <div className="schedule-feedback">
        <Empty title="Cargando programación…" />
      </div>
    );
  return null;
}

function ScheduleBusContents({
  data,
  schedule,
  preview,
  onSelect,
}: {
  data: Panel;
  schedule: Schedule;
  preview: boolean;
  onSelect: (padron: string, calculation: string) => void;
}) {
  const { filters, panel, searchPending, calculation } = schedule;
  const busy = panel.isFetching || searchPending;
  const selected = selectedScheduleFilter(filters);
  function open(padron: string) {
    if (calculation) onSelect(padron, calculation);
  }
  return (
    <section className="schedule-buses" aria-labelledby="schedule-buses-heading">
      <ScheduleBusHeading data={data} attention={selected === 'attention'} />
      <ScheduleQuickFilters selected={selected} preview={preview} />
      <ScheduleBusFilters
        data={data}
        filters={filters}
        preview={preview}
        onClear={schedule.clear}
      />
      <p role="status">{busy ? 'Actualizando selección…' : `${number(data.total)} buses`}</p>
      <ScheduleBusTable
        buses={data.items}
        locked={panel.isPlaceholderData || searchPending}
        open={open}
      />
      {data.total === 0 && <Empty title="No hay buses para estos filtros." />}
      <ScheduleBusPager total={data.total} offset={filters.offset} busy={busy} />
    </section>
  );
}

export function ScheduleBuses({
  schedule,
  preview,
  onSelect,
}: {
  schedule: Schedule;
  preview: boolean;
  onSelect: (padron: string, calculation: string) => void;
}) {
  const data = schedule.panel.data;
  return (
    <>
      <ScheduleBusNotice schedule={schedule} />
      {data && (
        <ScheduleBusContents
          data={data}
          schedule={schedule}
          preview={preview}
          onSelect={onSelect}
        />
      )}
    </>
  );
}
