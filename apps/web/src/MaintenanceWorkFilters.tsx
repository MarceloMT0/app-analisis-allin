import { Search } from 'lucide-react';
import { FilterToolbar } from './FilterToolbar';
import { HistoricalPicker } from './HistoricalPicker';
import { searchHint } from './textSearch';
import {
  clearWorkFields,
  type WorkAddressUpdate,
  type WorkFilters,
  type WorkScope,
} from './MaintenanceWorkState';

export function MaintenanceWorkFilters({
  filters,
  components = [],
  loaded,
  update,
}: {
  filters: WorkFilters;
  components?: WorkScope[];
  loaded: boolean;
  update: WorkAddressUpdate;
}) {
  const { query, condition, status, from, to, padron, scope } = filters;
  return (
    <FilterToolbar
      className="work-filters"
      additionalSelections={
        padron
          ? [
              {
                key: 'padron',
                label: 'Padrón',
                value: padron,
                remove: () => update({ padron: '' }, true),
              },
            ]
          : []
      }
    >
      <label className="work-search">
        Buscar
        <span>
          <Search size={18} />
          <input
            value={query}
            maxLength={200}
            placeholder="Padrón, componente u observación…"
            title={searchHint}
            onChange={(event) => update({ workQuery: event.target.value }, true, true)}
          />
        </span>
      </label>
      <HistoricalPicker
        value={scope}
        options={[{ component: '', system: '' }, ...components]}
        disabled={!loaded}
        emptyLabel="Todos los componentes"
        searchLabel="Buscar componente del trabajo"
        onChange={(item) =>
          update({ workComponent: item.component, workSystem: item.system }, true)
        }
      />
      <label>
        Trabajo
        <select
          value={condition}
          onChange={(event) => update({ workType: event.target.value }, true)}
        >
          <option value="">Todos</option>
          <option value="repair">Reparación</option>
          <option value="new">Reemplazo nuevo</option>
        </select>
      </label>
      <label>
        Estado
        <select
          value={status}
          onChange={(event) =>
            update({ workStatus: event.target.value === 'all' ? '' : event.target.value }, true)
          }
        >
          <option value="all">Todos</option>
          <option value="active">Registrados</option>
          <option value="voided">Anulados</option>
        </select>
      </label>
      <label>
        Desde
        <input
          type="date"
          value={from}
          onChange={(event) => update({ workFrom: event.target.value }, true)}
        />
      </label>
      <label>
        Hasta
        <input
          type="date"
          value={to}
          min={from || undefined}
          onChange={(event) => update({ workTo: event.target.value }, true)}
        />
      </label>
      <button className="text-button" onClick={() => update(clearWorkFields, true)}>
        Limpiar
      </button>
    </FilterToolbar>
  );
}
