import { Search } from 'lucide-react';
import { number, type FichaComponentDetail, type FichaComponentPanel } from './api';
import { fichaStateLabel as stateLabel } from './fichaLabels';
import { FilterToolbar } from './FilterToolbar';
import { MultiSelectFilter } from './MultiSelectFilter';
import { searchHint } from './textSearch';
import type { PartsLocation } from './fleetPartsLocation';
import { updatePartsLocation as update } from './fleetPartsRead';

const namedOption = (value: string) => ({ value, label: value });
const stateOption = (value: string) => ({ value, label: stateLabel(value) });

export function PartsIndexFilters({
  data,
  systems,
  search,
  onSearch,
}: {
  data?: FichaComponentPanel;
  systems: string[];
  search: string;
  onSearch: (value: string) => void;
}) {
  function clear() {
    onSearch('');
    update({ query: null, system: null });
  }

  return (
    <>
      <FilterToolbar className="parts-index-filters">
        <label className="parts-search">
          Buscar componente o código
          <div className="input-icon">
            <Search size={17} />
            <input
              aria-label="Buscar componente o código"
              title={searchHint}
              placeholder="Componente o código ERP…"
              value={search}
              maxLength={100}
              onChange={(event) => onSearch(event.target.value)}
            />
          </div>
        </label>
        <MultiSelectFilter
          label="Sistema"
          emptyLabel="Todos"
          options={(data?.systems ?? []).map(namedOption)}
          selected={systems}
          onChange={(value) => update({ system: value })}
        />
        <button className="text-button" onClick={clear}>
          Limpiar
        </button>
      </FilterToolbar>
      {data && !data.code_search_available && (
        <p className="parts-unknown">
          Los usos por código aún no están disponibles en esta publicación.
        </p>
      )}
    </>
  );
}

function toggleState(current: string[], value: string, selected: boolean) {
  return selected ? current.filter((item) => item !== value) : [...current, value];
}

function DetailSummary({ data, state }: { data: FichaComponentDetail; state: string[] }) {
  return (
    <div className="parts-summary" aria-label="Resumen del componente">
      <div>
        <span>Buses relacionados</span>
        <strong>{number(data.vehicle_count)}</strong>
      </div>
      <div>
        <span>Requieren atención</span>
        <strong>{number(data.attention_count)}</strong>
      </div>
      {Object.entries(data.state_counts).map(([value, count]) => {
        const selected = state.includes(value);
        return (
          <button
            key={value}
            className={selected ? 'selected' : ''}
            aria-pressed={selected}
            onClick={() => update({ state: toggleState(state, value, selected) })}
          >
            <span>{stateLabel(value)}</span>
            <strong>{number(count)}</strong>
          </button>
        );
      })}
    </div>
  );
}

function codeLabel(value: string, description?: string) {
  return description ? `${value} · ${description}` : value;
}

function CodeFilter({ data, code }: { data?: FichaComponentDetail; code: string }) {
  const selected = code ? [code] : [];
  const options = (data?.code_options ?? selected).map((value) => ({
    value,
    label: codeLabel(value, data?.code_descriptions?.[value]),
  }));
  return (
    <MultiSelectFilter
      label="Código consultado"
      emptyLabel="Todos los códigos"
      options={options}
      selected={selected}
      onChange={(values) => update({ code: values.find((value) => value !== code) ?? null })}
    />
  );
}

function CodeContext({ code, description }: { code: string; description?: string }) {
  return (
    <p className="parts-code-context">
      Consulta por código <strong>{code}</strong>
      {description && ` · ${description}`}. El estado y la vida corresponden al componente; cada bus
      muestra aparte el uso del código consultado.
    </p>
  );
}

type DetailFilters = {
  data?: FichaComponentDetail;
  filters: PartsLocation;
};

function DetailFilterControls({ data, filters }: DetailFilters) {
  const { family, state, code } = filters;
  return (
    <FilterToolbar className="parts-detail-filters">
      <MultiSelectFilter
        label="Familia"
        emptyLabel="Todas"
        options={(data?.families ?? family).map(namedOption)}
        selected={family}
        onChange={(value) => update({ family: value })}
      />
      <MultiSelectFilter
        label="Estado"
        emptyLabel="Todos"
        options={Object.keys(data?.state_counts ?? {}).map(stateOption)}
        selected={state}
        onChange={(value) => update({ state: value })}
      />
      <CodeFilter data={data} code={code} />
      <button
        className="text-button"
        onClick={() => update({ family: null, state: null, code: null })}
      >
        Limpiar
      </button>
    </FilterToolbar>
  );
}

export function PartsDetailFilters({ data, filters }: DetailFilters) {
  const { state, code } = filters;
  return (
    <>
      {data && <DetailSummary data={data} state={state} />}
      <DetailFilterControls data={data} filters={filters} />
      {code && <CodeContext code={code} description={data?.code_descriptions?.[code]} />}
    </>
  );
}
