import type { DashboardContext } from './AnalysisDashboardCard';
import { MultiSelectFilter } from './MultiSelectFilter';
import { updateDetailQuery } from './navigation';
import { SiteFilter } from './SiteFilter';

export type DashboardFilterOptions = {
  families: string[];
  sites?: { value: string; label: string }[];
  sites_available?: boolean;
  padrones?: { padron: string; family: string }[];
};

function PeriodFilter({
  period,
  from,
  to,
}: Pick<DashboardContext, 'from' | 'to'> & {
  period: string;
}) {
  return (
    <>
      <label>
        Período
        <select
          value={period}
          onChange={(e) =>
            updateDetailQuery(
              e.target.value === 'custom'
                ? { period: 'custom', dateFrom: from, dateTo: to }
                : { period: e.target.value },
            )
          }
        >
          <option value="12m">Últimos 12 meses</option>
          <option value="6m">Últimos 6 meses</option>
          <option value="all">Todo el histórico</option>
          <option value="custom">Personalizado</option>
        </select>
      </label>
      {period === 'custom' && (
        <>
          <label>
            Desde
            <input
              type="date"
              value={from}
              onChange={(e) => updateDetailQuery({ dateFrom: e.target.value })}
            />
          </label>
          <label>
            Hasta
            <input
              type="date"
              value={to}
              onChange={(e) => updateDetailQuery({ dateTo: e.target.value })}
            />
          </label>
        </>
      )}
    </>
  );
}

function padronOptions(
  choices: NonNullable<DashboardFilterOptions['padrones']>,
  family: DashboardContext['family'],
  selected: DashboardContext['padron'],
) {
  return choices
    .filter((p) => !family.length || family.includes(p.family) || selected.includes(p.padron))
    .map((p) => ({ value: p.padron, label: `${p.padron} · ${p.family}` }));
}

export function DashboardGlobalFilters({
  context,
  period,
  options,
  onApplyComponent,
}: {
  context: DashboardContext;
  period: string;
  options: DashboardFilterOptions | undefined;
  onApplyComponent: () => void;
}) {
  const { calculation, site = [], family, padron, from, to } = context;
  return (
    <>
      <div className="dashboard-filters">
        <PeriodFilter period={period} from={from} to={to} />
        <SiteFilter
          calculation={calculation}
          selected={site}
          options={options?.sites || []}
          available={options?.sites_available}
          onChange={(values) => updateDetailQuery({ site: values })}
        />
        <MultiSelectFilter
          label="Familia"
          emptyLabel="Todas"
          options={(options?.families || []).map((value) => ({ value, label: value }))}
          selected={family}
          onChange={(values) => updateDetailQuery({ family: values })}
        />
        <MultiSelectFilter
          label="Padrón"
          emptyLabel="Todos"
          options={padronOptions(options?.padrones || [], family, padron)}
          selected={padron}
          onChange={(values) => updateDetailQuery({ padron: values })}
        />
        <button className="button secondary" onClick={onApplyComponent}>
          Aplicar componente
        </button>
        <button
          className="text-button"
          onClick={() => {
            updateDetailQuery({
              period: '12m',
              site: null,
              family: null,
              padron: null,
              dateFrom: null,
              dateTo: null,
            });
          }}
        >
          Limpiar
        </button>
      </div>
      <p className="dashboard-context-note">
        Familia y padrón: todas las tarjetas. Período: solo historial. Los estados muestran el corte
        y la demanda su horizonte.
      </p>
    </>
  );
}
