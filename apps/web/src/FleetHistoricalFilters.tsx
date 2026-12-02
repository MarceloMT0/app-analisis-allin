import { BusFront, Layers, SlidersHorizontal } from 'lucide-react';
import { FilterToolbar } from './FilterToolbar';
import { MultiSelectFilter } from './MultiSelectFilter';
import { historyConditionLabels } from './fleetHistoricalLabels';
import { updateHistoryQuery } from './fleetHistoricalQuery';
import type {
  HistoricalCondition,
  HistoricalGrouping,
  HistoricalLifePanel,
} from './historicalLifeApi';
import { SiteFilter } from './SiteFilter';

function historyFilterChips(family: string, codes: string[], condition: HistoricalCondition) {
  return [
    { key: 'family', label: 'Familia', value: family },
    {
      key: 'condition',
      label: 'Condición',
      value: condition === 'GLOBAL' ? '' : historyConditionLabels[condition],
    },
  ]
    .filter(({ value }) => Boolean(value))
    .map((selection) => ({
      ...selection,
      remove: () => updateHistoryQuery({ [selection.key]: null }),
    }))
    .concat(
      codes.map((code) => ({
        key: `code:${code}`,
        label: 'Código',
        value: code,
        remove: () => updateHistoryQuery({ code: codes.filter((value) => value !== code) }),
      })),
    );
}

export function FleetHistoricalFilters({
  data,
  calculation,
  sites,
  family,
  codes,
  condition,
  group,
  offset,
}: {
  data: HistoricalLifePanel;
  calculation: string;
  sites: string[];
  family: string;
  codes: string[];
  condition: HistoricalCondition;
  group: HistoricalGrouping;
  offset: number;
}) {
  const chips = historyFilterChips(family, codes, condition);
  return (
    <FilterToolbar className="history-filters" additionalSelections={chips}>
      <SiteFilter
        calculation={calculation}
        selected={sites}
        onChange={(site) => updateHistoryQuery({ site })}
      />
      <label>
        <span className="history-icon-label">
          <SlidersHorizontal size={16} aria-hidden="true" />
          Condición
        </span>
        <select
          value={condition}
          onChange={(event) => updateHistoryQuery({ condition: event.target.value })}
        >
          <option value="GLOBAL">Todas</option>
          <option value="NUEVO">Nuevo</option>
          <option value="REPARADO">Reparado</option>
        </select>
      </label>
      <label>
        <span className="history-icon-label">
          <BusFront size={16} aria-hidden="true" />
          Familia
        </span>
        <select
          value={family}
          onChange={(event) => updateHistoryQuery({ family: event.target.value || null })}
        >
          <option value="">Toda la flota</option>
          {data.families.map((value) => (
            <option key={value}>{value}</option>
          ))}
        </select>
      </label>
      <div className="history-code-filter">
        <MultiSelectFilter
          label="Códigos ERP"
          emptyLabel="Todos los códigos"
          options={data.codes.map((value) => ({
            value,
            label: data.code_descriptions?.[value]
              ? `${value} · ${data.code_descriptions[value]}`
              : value,
          }))}
          selected={codes}
          selectionLabel={codes.length > 1 ? `${codes.length} códigos seleccionados` : undefined}
          onChange={(code) => updateHistoryQuery({ code })}
        />
      </div>
      <label>
        <span className="history-icon-label">
          <Layers size={16} aria-hidden="true" />
          Desglosar por
        </span>
        <select
          value={group}
          onChange={(event) => updateHistoryQuery({ groupBy: event.target.value })}
        >
          <option value="family">Familia</option>
          <option value="code">Código</option>
          <option value="family_code">Familia y código</option>
        </select>
      </label>
      <button
        className="text-button"
        disabled={![sites.length, chips.length, group !== 'family', offset].some(Boolean)}
        onClick={() =>
          updateHistoryQuery({
            site: null,
            family: null,
            code: null,
            condition: null,
            groupBy: null,
          })
        }
      >
        Limpiar
      </button>
    </FilterToolbar>
  );
}
