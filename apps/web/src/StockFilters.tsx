import { InterventionPicker } from './InterventionPicker';
import { MultiSelectFilter, type FilterOption } from './MultiSelectFilter';
import type { ViewQueryPatch } from './queryFilters';
import {
  type StockOptions,
  type StockTab,
  stockReviewReasons,
  stockStateLabels,
} from './stockData';
import { searchHint } from './textSearch';

type StockFilterProps = {
  params: URLSearchParams;
  onChange: (values: ViewQueryPatch) => void;
};

function CoverageFilter({ params, onChange }: StockFilterProps) {
  return (
    <MultiSelectFilter
      label="Estado"
      emptyLabel="Todos"
      options={Object.entries(stockStateLabels).map(([value, label]) => ({ value, label }))}
      selected={params.getAll('state')}
      onChange={(state) => onChange({ state })}
    />
  );
}

function InventoryFilters({ params, onChange }: StockFilterProps) {
  return (
    <>
      <label>
        Condición
        <select
          value={params.get('condition') || ''}
          onChange={(event) => onChange({ condition: event.target.value })}
        >
          {['', 'Nuevo', 'Reparado', 'Usado', 'Otra'].map((value) => (
            <option key={value} value={value}>
              {value || 'Todas'}
            </option>
          ))}
        </select>
      </label>
      <label>
        Demanda
        <select
          value={params.get('demand') || ''}
          onChange={(event) => onChange({ demand: event.target.value })}
        >
          <option value="">Todas</option>
          <option value="yes">Con demanda prevista</option>
          <option value="no">Sin demanda prevista</option>
        </select>
      </label>
      <label className="stock-check">
        <input
          type="checkbox"
          checked={params.get('no_recent') === 'true'}
          onChange={(event) => onChange({ no_recent: event.target.checked ? 'true' : null })}
        />{' '}
        Sin salidas en 90 días
      </label>
    </>
  );
}

function ReviewFilter({ params, onChange }: StockFilterProps) {
  return (
    <label>
      Motivo
      <select
        value={params.get('reason') || ''}
        onChange={(event) => onChange({ reason: event.target.value })}
      >
        <option value="">Todos</option>
        {Object.entries(stockReviewReasons).map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
    </label>
  );
}

const tabFilter = {
  coverage: CoverageFilter,
  inventory: InventoryFilters,
  review: ReviewFilter,
};

export function StockFilters({
  params,
  tab,
  components,
  siteOptions,
  site,
  period,
  draft,
  onSearch,
  onChange,
  onClear,
}: StockFilterProps & {
  tab: StockTab;
  components: StockOptions['components'];
  siteOptions: FilterOption[];
  site: string;
  period: string;
  draft: string;
  onSearch: (value: string) => void;
  onClear: () => void;
}) {
  const TabFilter = tabFilter[tab];
  return (
    <div className="stock-section">
      <div className="stock-filters">
        <label className="stock-search">
          Buscar producto, código o componente
          <input
            value={draft}
            onChange={(event) => onSearch(event.target.value)}
            placeholder="Descripción o código…"
            title={searchHint}
          />
        </label>
        <InterventionPicker
          label="Componente controlado"
          value={params.get('component_scope') || ''}
          options={[
            { value: '', label: 'Todos los componentes' },
            ...components.map(([component, system]) => ({
              value: JSON.stringify([component, system]),
              label: component,
              detail: system || 'Sin sistema',
            })),
          ]}
          onChange={(component_scope) => onChange({ component_scope })}
        />
        <InterventionPicker
          label="Sede"
          value={site}
          options={[{ value: '', label: 'Todas' }, ...siteOptions]}
          onChange={(value) => onChange({ site: value, warehouse: null, sector: null })}
        />
        <label>
          Horizonte
          <select value={period} onChange={(event) => onChange({ horizon: event.target.value })}>
            {[30, 60, 90].map((value) => (
              <option key={value} value={value}>
                {value} días
              </option>
            ))}
          </select>
        </label>
        <TabFilter params={params} onChange={onChange} />
        <label>
          Ordenar
          <select
            value={params.get('sort') || 'priority'}
            onChange={(event) => onChange({ sort: event.target.value })}
          >
            <option value="priority">Prioridad</option>
            <option value="description">Descripción</option>
            <option value="code">Código</option>
          </select>
        </label>
        <button className="link-button" onClick={onClear}>
          Limpiar
        </button>
      </div>
    </div>
  );
}
