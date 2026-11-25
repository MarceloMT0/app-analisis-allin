import { HistoricalPicker } from './HistoricalPicker';
import { MultiSelectFilter } from './MultiSelectFilter';
import { DashboardExtraFilters } from './DashboardExtraFilters';
import type { DashboardContext } from './AnalysisDashboardCard';
import {
  catalog,
  extended,
  hasComponent,
  hasCondition,
  sourceOf,
  stateOptions,
  type CardFilter,
  type Kind,
} from './analysisCardCatalog';

type ComponentScope = { component: string; system: string };
export type CardFilterOptions = {
  components: ComponentScope[];
  systems?: string[];
  conditions?: string[];
  part_states?: string[];
  projection_units?: string[];
  output_units?: string[];
  case_units?: string[];
  maintenance_types?: string[];
  case_types?: string[];
  severities?: string[];
};

export function DashboardCardFilterFields({
  id,
  selected,
  options,
  pending,
  context,
  change,
  onBulk,
  onClose,
}: {
  id: Kind;
  selected: CardFilter;
  options: CardFilterOptions | undefined;
  pending: boolean;
  context: DashboardContext;
  change: (filter: CardFilter | null) => void;
  onBulk: (scope: ComponentScope) => void;
  onClose: () => void;
}) {
  const source = sourceOf(id);
  let component = { component: '', system: '' };
  try {
    if (selected.componentScope) {
      const pair = JSON.parse(selected.componentScope);
      component = { component: pair[0], system: pair[1] };
    }
  } catch {
    /* Invalid URLs are shown above. */
  }
  return (
    <div className="dashboard-local-editor">
      <p>Se aplican dentro de las familias y padrones seleccionados.</p>
      {hasComponent(id) && (
        <>
          <HistoricalPicker
            value={component}
            options={[{ component: '', system: '' }, ...(options?.components || [])]}
            disabled={pending}
            emptyLabel="Todos los componentes"
            searchLabel="Buscar componente"
            onChange={(item) =>
              change({
                componentScope: item.component
                  ? JSON.stringify([item.component, item.system])
                  : undefined,
              })
            }
          />
          <label>
            Sistema
            <select
              value={selected.system === undefined ? '__all' : selected.system}
              onChange={(e) =>
                change({
                  system: e.target.value === '__all' ? undefined : e.target.value,
                })
              }
            >
              <option value="__all">Todos los sistemas</option>
              {(options?.systems || []).map((s) => (
                <option key={s} value={s}>
                  {s || 'Sin sistema'}
                </option>
              ))}
            </select>
          </label>
        </>
      )}
      {hasCondition(id) && (
        <label>
          Condición
          <select
            aria-label="Condición"
            value={selected.condition || ''}
            onChange={(e) => change({ condition: e.target.value || undefined })}
          >
            <option value="">Todas</option>
            {(options?.conditions || []).filter(Boolean).map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
      )}
      {source === 'preventive' && (
        <MultiSelectFilter
          label="Estado de MP"
          emptyLabel="Todos"
          options={stateOptions}
          selected={selected.states || []}
          onChange={(states) => change({ states })}
        />
      )}
      {source === 'parts' && (
        <MultiSelectFilter
          label="Estado del componente"
          emptyLabel="Todos"
          options={(options?.part_states || []).map((s) => ({ value: s, label: s }))}
          selected={selected.states || []}
          onChange={(states) => change({ states })}
        />
      )}
      {['repeated', 'cases', 'liquids'].includes(source) && (
        <>
          <MultiSelectFilter
            label="Tipo de caso"
            emptyLabel="Todos"
            options={(options?.case_types || []).map((s) => ({ value: s, label: s }))}
            selected={selected.caseTypes || []}
            onChange={(caseTypes) => change({ caseTypes })}
          />
          <MultiSelectFilter
            label="Severidad"
            emptyLabel="Todas"
            options={(options?.severities || []).map((s) => ({ value: s, label: s }))}
            selected={selected.severities || []}
            onChange={(severities) => change({ severities })}
          />
        </>
      )}
      {['projection', 'demand', 'historical_demand', 'cross', 'cross_parts'].includes(source) && (
        <>
          <label>
            Horizonte
            <select
              aria-label="Horizonte"
              value={selected.horizon || 90}
              onChange={(e) => change({ horizon: Number(e.target.value) as 30 | 60 | 90 })}
            >
              {[30, 60, 90].map((d) => (
                <option value={d} key={d}>
                  Próximos {d} días
                </option>
              ))}
            </select>
          </label>
          <label>
            {source === 'historical_demand' &&
            id.startsWith('doc_13_') &&
            !['doc_13_product', 'doc_13_associations'].includes(id)
              ? 'Unidad del respaldo'
              : 'Unidad'}
            <select
              value={selected.unit === undefined ? '__all' : selected.unit}
              onChange={(e) =>
                change({
                  unit: e.target.value === '__all' ? undefined : e.target.value,
                })
              }
            >
              <option value="__all">Todas las unidades</option>
              {[
                ...new Set([
                  ...(selected.unit ? [selected.unit] : []),
                  ...(source === 'historical_demand'
                    ? ['UN', 'L', 'GLN', ...(options?.output_units || [])]
                    : []),
                  ...(options?.projection_units || []),
                ]),
              ].map((s) => (
                <option key={s} value={s}>
                  {s || 'Sin unidad'}
                </option>
              ))}
            </select>
          </label>
          <label>
            Origen de selección
            <select
              value={selected.origin || ''}
              onChange={(e) =>
                change({
                  origin: (e.target.value as CardFilter['origin']) || undefined,
                })
              }
            >
              <option value="">Todos</option>
              <option value="padron">Historial del padrón</option>
              <option value="flota">Historial de la flota</option>
              <option value="unresolved">Sin selección</option>
            </select>
          </label>
        </>
      )}
      {extended(id) && (
        <DashboardExtraFilters
          id={id}
          filter={selected}
          calculation={context.calculation}
          context={context}
          maintenanceTypes={options?.maintenance_types || []}
          units={
            ['cases', 'liquids'].includes(source)
              ? options?.case_units || []
              : options?.output_units || []
          }
          change={change}
        />
      )}
      {catalog[id].source === 'composition' && (
        <p>Esta tarjeta usa únicamente los filtros globales de flota.</p>
      )}
      <div className="header-actions">
        <button className="button secondary" onClick={() => change(null)}>
          Restablecer filtros
        </button>
        {hasComponent(id) && selected.componentScope && (
          <button className="button secondary" onClick={() => onBulk(component)}>
            Aplicar a tarjetas compatibles
          </button>
        )}
        <button className="button primary" onClick={onClose}>
          Listo
        </button>
      </div>
    </div>
  );
}
