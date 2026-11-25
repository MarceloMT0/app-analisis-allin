import { DashboardCasePicker, isDetailedCaseDomain } from './DashboardCasePicker';
import { DashboardFilterSearch } from './DashboardFilterSearch';
import { DashboardExactFilter } from './DashboardExactFilter';
import type { DashboardContext } from './AnalysisDashboardCard';
import {
  sourceOf,
  hasUnit,
  hasProjectionScope,
  hasMaintenance,
  hasCodeSearch,
  hasWorkOrderSearch,
  hasTopFilter,
  type CardFilter,
  type Kind,
} from './analysisCardCatalog';

const textFields = [
  { key: 'query', label: 'Buscar en esta tarjeta', applies: () => true },
  { key: 'code', label: 'Producto o código', applies: hasCodeSearch },
  { key: 'workOrder', label: 'Orden de trabajo', applies: hasWorkOrderSearch },
] as const;

function MaintenanceTypeFilter({
  value,
  types,
  onChange,
}: {
  value?: string;
  types: string[];
  onChange: (value: string | undefined) => void;
}) {
  const choices = new Set(value ? [value, ...types] : types);
  return (
    <label>
      Tipo de MP
      <select
        aria-label="Tipo de MP"
        value={value || ''}
        onChange={(event) => onChange(event.target.value || undefined)}
      >
        <option value="">Todos los MP</option>
        {Array.from(choices, (mp) => (
          <option key={mp}>{mp}</option>
        ))}
      </select>
    </label>
  );
}

function RankingGroupsFilter({
  value,
  onChange,
}: {
  value?: number;
  onChange: (value: number) => void;
}) {
  return (
    <label>
      Grupos del ranking
      <select
        aria-label="Grupos del ranking"
        value={value || 10}
        onChange={(event) => onChange(Number(event.target.value))}
      >
        {[5, 10, 20, 30].map((n) => (
          <option key={n} value={n}>
            Top {n}
          </option>
        ))}
      </select>
    </label>
  );
}

const noOptions: string[] = [];

export function DashboardExtraFilters({
  id,
  filter,
  change,
  units = noOptions,
  maintenanceTypes = noOptions,
  context,
}: {
  id: Kind;
  filter: CardFilter;
  change: (filter: CardFilter) => void;
  units?: string[];
  maintenanceTypes?: string[];
  context: DashboardContext;
}) {
  const domain = sourceOf(id);
  return (
    <>
      {hasMaintenance(id) && (
        <MaintenanceTypeFilter
          value={filter.maintenance}
          types={maintenanceTypes}
          onChange={(maintenance) => change({ maintenance })}
        />
      )}
      {hasUnit(id) && !hasProjectionScope(id) && (
        <DashboardExactFilter
          label="Unidad"
          allLabel="Todas las unidades"
          emptyLabel="Sin unidad"
          value={filter.unit}
          options={units}
          onChange={(unit) => change({ unit })}
        />
      )}
      {textFields
        .filter((field) => field.applies(id))
        .map(({ key, label }) => (
          <DashboardFilterSearch
            key={key}
            label={label}
            value={filter[key] || ''}
            onChange={(value) => change({ [key]: value || undefined })}
          />
        ))}
      {hasTopFilter(id) && (
        <RankingGroupsFilter value={filter.top} onChange={(top) => change({ top })} />
      )}
      {isDetailedCaseDomain(domain) && (
        <DashboardCasePicker
          domain={domain}
          context={context}
          filter={filter}
          onChange={(caseId) => change({ caseId })}
        />
      )}
    </>
  );
}
