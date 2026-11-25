import { CalendarDays, Droplets, Search } from 'lucide-react';
import { date } from './api';
import { FilterToolbar } from './FilterToolbar';
import { MultiSelectFilter } from './MultiSelectFilter';
import { SiteFilter } from './SiteFilter';
import { updateLiquidQuery } from './fleetLiquidNavigation';
import type { LiquidOptions } from './liquidConsumptionApi';
import { searchHint } from './textSearch';

function LiquidDate({
  end,
  metadata,
}: {
  end: string;
  metadata: Pick<LiquidOptions, 'coverage_start' | 'coverage_end'>;
}) {
  return (
    <label>
      <span className="fleet-liquid-label">
        <CalendarDays size={16} aria-hidden="true" />
        Hasta
      </span>
      <input
        type="date"
        value={end}
        min={metadata.coverage_start || undefined}
        max={metadata.coverage_end || undefined}
        onChange={(event) => updateLiquidQuery({ until: event.target.value || null })}
      />
    </label>
  );
}

export function FleetLiquidFilters({
  metadata,
  calculation,
  liquid,
  until,
  end,
  sites,
  families,
  search,
  onSearch,
  canClear,
}: {
  metadata: LiquidOptions;
  calculation: string;
  liquid: string;
  until: string;
  end: string;
  sites: string[];
  families: string[];
  search: string;
  onSearch: (value: string) => void;
  canClear: boolean;
}) {
  return (
    <div className="fleet-liquid-controls">
      {!!sites.length && (
        <p className="notice">
          Ventanas con salidas en{' '}
          {sites.map((site) => (site === '__none__' ? 'Sin sede' : site)).join(', ')}. Recorrido y
          comparativos globales conservados.
        </p>
      )}
      <FilterToolbar
        className="fleet-liquid-filters"
        additionalSelections={
          until
            ? [
                {
                  key: 'until',
                  label: 'Hasta',
                  value: date(until),
                  remove: () => updateLiquidQuery({ until: null }),
                },
              ]
            : []
        }
      >
        <label>
          <span className="fleet-liquid-label">
            <Droplets size={16} aria-hidden="true" />
            Líquido
          </span>
          <select
            value={liquid}
            onChange={(event) => updateLiquidQuery({ liquid: event.target.value })}
          >
            <option value="" disabled>
              Seleccionar líquido
            </option>
            {metadata.liquids.map((item) => (
              <option key={item.id} value={item.id}>
                {item.component} · {item.system}
              </option>
            ))}
          </select>
        </label>
        <LiquidDate metadata={metadata} end={end} />
        <SiteFilter
          calculation={calculation}
          selected={sites}
          onChange={(site) => updateLiquidQuery({ site })}
        />
        <MultiSelectFilter
          label="Familia"
          emptyLabel="Todas las familias"
          options={metadata.families.map((value) => ({ value, label: value }))}
          selected={families}
          onChange={(family) => updateLiquidQuery({ family })}
        />
        <label className="search-field">
          <span>Buscar bus</span>
          <div className="search-input">
            <Search size={17} aria-hidden="true" />
            <input
              value={search}
              maxLength={100}
              onChange={(event) => onSearch(event.target.value)}
              placeholder="Padrón o familia…"
              title={searchHint}
            />
          </div>
        </label>
        <button
          className="text-button"
          disabled={!canClear}
          onClick={() => {
            onSearch('');
            updateLiquidQuery({ site: null, until: null, family: null, query: null });
          }}
        >
          Limpiar
        </button>
      </FilterToolbar>
    </div>
  );
}
