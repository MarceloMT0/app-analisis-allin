import { HistoricalPicker, historicalIdentity, type HistoricalIdentity } from './HistoricalPicker';
import { MultiSelectFilter, type FilterOption } from './MultiSelectFilter';
import { DashboardExtraFilters } from './DashboardExtraFilters';
import { DashboardUnitFilter } from './DashboardUnitFilter';
import type { DashboardContext } from './AnalysisDashboardCard';
import {
  extended,
  hasBackingUnitFilter,
  hasCaseFilters,
  hasComponent,
  hasCondition,
  hasProjectionScope,
  sourceOf,
  stateOptions,
  type CardFilter,
  type Kind,
} from './analysisCardCatalog';

export type CardFilterOptions = {
  components: HistoricalIdentity[];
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

type FieldProps = {
  id: Kind;
  selected: CardFilter;
  options: CardFilterOptions | undefined;
  change: (filter: CardFilter) => void;
};

const anyComponent = { component: '', system: '' };
const anySystem = '__all';
const noOptions: string[] = [];

function componentScope(scope: string | undefined): HistoricalIdentity {
  if (!scope) return anyComponent;
  try {
    const [component, system] = JSON.parse(scope) as [string, string];
    return { component, system };
  } catch {
    // The dashboard handles invalid links above the editor.
    return anyComponent;
  }
}

function ComponentFilterFields({
  selected,
  options,
  change,
  component,
  pending,
}: Omit<FieldProps, 'id'> & { component: HistoricalIdentity; pending: boolean }) {
  return (
    <>
      <HistoricalPicker
        value={component}
        options={[anyComponent, ...(options?.components ?? [])]}
        disabled={pending}
        emptyLabel="Todos los componentes"
        searchLabel="Buscar componente"
        onChange={(item) =>
          change({ componentScope: item.component ? historicalIdentity(item) : undefined })
        }
      />
      <label>
        Sistema
        <select
          value={selected.system ?? anySystem}
          onChange={(e) =>
            change({ system: e.target.value === anySystem ? undefined : e.target.value })
          }
        >
          <option value={anySystem}>Todos los sistemas</option>
          {(options?.systems ?? []).map((system) => (
            <option key={system} value={system}>
              {system || 'Sin sistema'}
            </option>
          ))}
        </select>
      </label>
    </>
  );
}

function ConditionFilterField({ selected, options, change }: Omit<FieldProps, 'id'>) {
  return (
    <label>
      Condición
      <select
        aria-label="Condición"
        value={selected.condition || ''}
        onChange={(e) => change({ condition: e.target.value || undefined })}
      >
        <option value="">Todas</option>
        {(options?.conditions ?? []).filter(Boolean).map((condition) => (
          <option key={condition}>{condition}</option>
        ))}
      </select>
    </label>
  );
}

type ListField = {
  field: 'states' | 'caseTypes' | 'severities';
  label: string;
  emptyLabel: string;
  choices: FilterOption[];
};

function namedOptions(values: string[] = noOptions) {
  return values.map((value) => ({ value, label: value }));
}

function listFields(id: Kind, options?: CardFilterOptions): ListField[] {
  const source = sourceOf(id);
  if (source === 'preventive')
    return [{ field: 'states', label: 'Estado de MP', emptyLabel: 'Todos', choices: stateOptions }];
  if (source === 'parts')
    return [
      {
        field: 'states',
        label: 'Estado del componente',
        emptyLabel: 'Todos',
        choices: namedOptions(options?.part_states),
      },
    ];
  if (!hasCaseFilters(id)) return [];
  return [
    {
      field: 'caseTypes',
      label: 'Tipo de caso',
      emptyLabel: 'Todos',
      choices: namedOptions(options?.case_types),
    },
    {
      field: 'severities',
      label: 'Severidad',
      emptyLabel: 'Todas',
      choices: namedOptions(options?.severities),
    },
  ];
}

const defaultBackingUnits = ['UN', 'L', 'GLN'];

function projectionUnitScope(id: Kind, options: CardFilterOptions | undefined) {
  const units = options?.projection_units ?? noOptions;
  if (sourceOf(id) !== 'historical_demand') return { label: 'Unidad', units };
  return {
    label: hasBackingUnitFilter(id) ? 'Unidad del respaldo' : 'Unidad',
    units: defaultBackingUnits.concat(options?.output_units ?? noOptions, units),
  };
}

function ProjectionFilterFields({ id, selected, options, change }: FieldProps) {
  const unitScope = projectionUnitScope(id, options);
  return (
    <>
      <label>
        Horizonte
        <select
          aria-label="Horizonte"
          value={selected.horizon || 90}
          onChange={(e) => change({ horizon: Number(e.target.value) as 30 | 60 | 90 })}
        >
          {[30, 60, 90].map((days) => (
            <option value={days} key={days}>
              Próximos {days} días
            </option>
          ))}
        </select>
      </label>
      <DashboardUnitFilter
        {...unitScope}
        value={selected.unit}
        onChange={(unit) => change({ unit })}
      />
      <label>
        Origen de selección
        <select
          value={selected.origin || ''}
          onChange={(e) =>
            change({ origin: (e.target.value as CardFilter['origin']) || undefined })
          }
        >
          <option value="">Todos</option>
          <option value="padron">Historial del padrón</option>
          <option value="flota">Historial de la flota</option>
          <option value="unresolved">Sin selección</option>
        </select>
      </label>
    </>
  );
}

function readUnits(id: Kind, options: CardFilterOptions | undefined) {
  return (
    (['cases', 'liquids'].includes(sourceOf(id)) ? options?.case_units : options?.output_units) ??
    noOptions
  );
}

function FilterActions({
  component,
  componentSupported,
  activeScope,
  onBulk,
  onReset,
  onClose,
}: {
  component: HistoricalIdentity;
  componentSupported: boolean;
  activeScope?: string;
  onBulk: (component: HistoricalIdentity) => void;
  onReset: () => void;
  onClose: () => void;
}) {
  return (
    <div className="header-actions">
      <button className="button secondary" onClick={onReset}>
        Restablecer filtros
      </button>
      {componentSupported && activeScope && (
        <button className="button secondary" onClick={() => onBulk(component)}>
          Aplicar a tarjetas compatibles
        </button>
      )}
      <button className="button primary" onClick={onClose}>
        Listo
      </button>
    </div>
  );
}

export function DashboardCardFilterFields({
  id,
  selected,
  options,
  pending,
  context,
  change,
  onBulk,
  onClose,
}: Omit<FieldProps, 'change'> & {
  pending: boolean;
  context: DashboardContext;
  change: (filter: CardFilter | null) => void;
  onBulk: (scope: HistoricalIdentity) => void;
  onClose: () => void;
}) {
  const component = componentScope(selected.componentScope);
  const componentSupported = hasComponent(id);
  const fields = { id, selected, options, change };
  return (
    <div className="dashboard-local-editor">
      <p>Se aplican dentro de las familias y padrones seleccionados.</p>
      {componentSupported && (
        <ComponentFilterFields {...fields} component={component} pending={pending} />
      )}
      {hasCondition(id) && <ConditionFilterField {...fields} />}
      {listFields(id, options).map(({ field, label, emptyLabel, choices }) => (
        <MultiSelectFilter
          key={field}
          label={label}
          emptyLabel={emptyLabel}
          options={choices}
          selected={selected[field] ?? noOptions}
          onChange={(values) => change({ [field]: values })}
        />
      ))}
      {hasProjectionScope(id) && <ProjectionFilterFields {...fields} />}
      {extended(id) && (
        <DashboardExtraFilters
          id={id}
          filter={selected}
          calculation={context.calculation}
          context={context}
          maintenanceTypes={options?.maintenance_types}
          units={readUnits(id, options)}
          change={change}
        />
      )}
      {sourceOf(id) === 'composition' && (
        <p>Esta tarjeta usa únicamente los filtros globales de flota.</p>
      )}
      <FilterActions
        component={component}
        componentSupported={componentSupported}
        activeScope={selected.componentScope}
        onBulk={onBulk}
        onReset={() => change(null)}
        onClose={onClose}
      />
    </div>
  );
}
