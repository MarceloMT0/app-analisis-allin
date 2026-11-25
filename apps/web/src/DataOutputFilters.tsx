import { useState } from 'react';
import { ListFilter, Search } from 'lucide-react';
import type { AnalysisOutputs } from './api';
import { AnalysisScopeFilter } from './AnalysisScopeFilter';
import type { OutputFilterValues } from './dataOutputsRead';
import { MultiSelectFilter } from './MultiSelectFilter';
import { SiteFilter } from './SiteFilter';
import { searchHint } from './textSearch';

export type ChangeOutputFilters = (
  values: Record<string, string | string[]>,
  replace?: boolean,
) => void;
type FilterProps = {
  values: OutputFilterValues;
  options?: AnalysisOutputs['options'];
  filter: ChangeOutputFilters;
};

const selectOptions = (values?: string[]) =>
  (values || []).map((value) => ({ value, label: value }));
const clearedFilters = {
  outputsQuery: '',
  outputsFrom: '',
  outputsTo: '',
  outputsComponent: [],
  outputsPadron: [],
  site: [],
  outputsFamily: [],
  outputsSystem: [],
  outputsSort: '',
  componentScope: '',
  outputsCondition: '',
  outputsExactSystem: '',
};

function OtherOutputFilters({ values, options, filter }: FilterProps) {
  return (
    <div className="data-output-extra">
      <SiteFilter
        calculation={values.calculation}
        selected={values.site}
        options={options?.sites || []}
        available={options?.sites_available}
        onChange={(site) => filter({ site })}
      />
      <MultiSelectFilter
        label="Familia"
        emptyLabel="Todas"
        options={selectOptions(options?.families)}
        selected={values.family}
        onChange={(outputsFamily) => filter({ outputsFamily })}
      />
      <MultiSelectFilter
        label="Sistema"
        emptyLabel="Todos"
        options={selectOptions(options?.systems)}
        selected={values.system}
        onChange={(outputsSystem) => filter({ outputsSystem })}
      />
      <label>
        Ordenar
        <select
          aria-label="Ordenar salidas"
          value={values.sort}
          onChange={(e) => filter({ outputsSort: e.target.value })}
        >
          <option value="date_desc">Más recientes primero</option>
          <option value="date_asc">Más antiguas primero</option>
        </select>
      </label>
    </div>
  );
}

export function DataOutputFilters({ values, options, filter }: FilterProps) {
  const { site, family, system, sort, query, from, to, component, padron } = values;
  const hasExtra = site.length + family.length + system.length + Number(sort === 'date_asc');
  const [more, setMore] = useState(hasExtra > 0);
  return (
    <section className="data-output-panel" aria-label="Filtros de salidas">
      <div className="data-output-filters">
        <label className="data-output-search">
          Buscar
          <span>
            <Search size={17} />
            <input
              value={query}
              maxLength={200}
              placeholder="Producto, componente, padrón u OT…"
              title={searchHint}
              onChange={(e) => filter({ outputsQuery: e.target.value }, true)}
            />
          </span>
        </label>
        <label>
          Desde
          <input
            type="date"
            value={from}
            aria-label="Desde"
            onChange={(e) => filter({ outputsFrom: e.target.value })}
          />
        </label>
        <label>
          Hasta
          <input
            type="date"
            value={to}
            aria-label="Hasta"
            onChange={(e) => filter({ outputsTo: e.target.value })}
          />
        </label>
        <MultiSelectFilter
          label="Componente"
          emptyLabel="Todos"
          options={selectOptions(options?.components)}
          selected={component}
          onChange={(outputsComponent) => filter({ outputsComponent })}
        />
        <MultiSelectFilter
          label="Padrón"
          emptyLabel="Todos"
          options={selectOptions(options?.padrones)}
          selected={padron}
          onChange={(outputsPadron) => filter({ outputsPadron })}
        />
        <button
          className="button secondary data-output-more"
          aria-expanded={more}
          onClick={() => setMore(!more)}
        >
          <ListFilter size={17} />
          Más filtros{hasExtra > 0 && <span>{hasExtra}</span>}
        </button>
        <button className="text-button data-output-clear" onClick={() => filter(clearedFilters)}>
          Limpiar
        </button>
      </div>
      {more && <OtherOutputFilters values={values} options={options} filter={filter} />}
    </section>
  );
}

export function DataOutputScope({ values, filter }: Pick<FilterProps, 'values' | 'filter'>) {
  const { condition, exactSystem, componentScope } = values;
  return (
    <>
      {(condition !== null || exactSystem !== null) && (
        <div className="analysis-scope-filter">
          {condition !== null && (
            <button onClick={() => filter({ outputsCondition: '' })}>{condition} ×</button>
          )}
          {exactSystem !== null && (
            <button onClick={() => filter({ outputsExactSystem: '' })}>
              Sistema: {exactSystem || 'Sin sistema'} ×
            </button>
          )}
        </div>
      )}
      <AnalysisScopeFilter value={componentScope} clear={() => filter({ componentScope: '' })} />
    </>
  );
}
