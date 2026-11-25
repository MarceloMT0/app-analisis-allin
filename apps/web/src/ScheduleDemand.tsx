import { useEffect, useRef, useState } from 'react';
import { Search } from 'lucide-react';
import { FilterToolbar } from './FilterToolbar';
import { updateDetailQuery, useViewState } from './navigation';
import { DemandProducts, DemandUnresolved } from './ScheduleDemandReaders';
import { readDemandListView, type DemandListView } from './scheduleDemandReader';
import { searchHint } from './textSearch';

const clearListPages = { demandProductOffset: null, demandUnresolvedOffset: null };
const clearDemandSelection = {
  ...clearListPages,
  demandProduct: null,
  demandBreakdownOffset: null,
};

const demandViews = {
  products: {
    tab: 'Productos previstos',
    label: 'Buscar producto',
    accessibleName: 'Buscar producto en demanda',
    placeholder: 'Descripción o código…',
  },
  unresolved: {
    tab: 'Por resolver',
    label: 'Buscar padrón o componente',
    accessibleName: 'Buscar padrón o componente',
    placeholder: 'Padrón o componente…',
  },
};

function DemandFilters({
  view,
  query,
  period,
}: {
  view: DemandListView;
  query: string;
  period: number;
}) {
  const field = demandViews[view];
  return (
    <FilterToolbar className="schedule-demand-filters">
      <label className="search-label">
        {field.label}
        <div className="input-icon">
          <Search size={17} />
          <input
            aria-label={field.accessibleName}
            title={searchHint}
            placeholder={field.placeholder}
            value={query}
            onChange={(event) =>
              updateDetailQuery({ demandQuery: event.target.value || null, ...clearListPages })
            }
          />
        </div>
      </label>
      <label>
        Demanda para
        <select
          aria-label="Período de demanda"
          value={period}
          onChange={(event) =>
            updateDetailQuery({
              demandPeriod: event.target.value === '90' ? null : event.target.value,
              ...clearDemandSelection,
            })
          }
        >
          {[30, 60, 90].map((days) => (
            <option value={days} key={days}>
              Próximos {days} días
            </option>
          ))}
        </select>
      </label>
    </FilterToolbar>
  );
}

function DemandTabs({
  view,
  onSelect,
}: {
  view: DemandListView;
  onSelect: (value: DemandListView) => void;
}) {
  return (
    <nav className="schedule-demand-tabs" aria-label="Vistas de demanda">
      {(Object.keys(demandViews) as DemandListView[]).map((option) => (
        <button
          key={option}
          className={view === option ? 'selected' : ''}
          aria-pressed={view === option}
          onClick={() => onSelect(option)}
        >
          {demandViews[option].tab}
        </button>
      ))}
    </nav>
  );
}

export function ScheduleDemand({
  calculationId,
  onSelectVehicle,
}: {
  calculationId: string;
  onSelectVehicle: (padron: string, calculation: string) => void;
}) {
  const lastCalculation = useRef(calculationId);
  const [period] = useViewState('demandPeriod', 90);
  const [rawView, setView] = useViewState('demandView', 'products');
  const view = readDemandListView(rawView);
  const [query] = useViewState('demandQuery', '');
  const [search, setSearch] = useState(query);

  useEffect(() => {
    if (lastCalculation.current === calculationId) return;
    lastCalculation.current = calculationId;
    updateDetailQuery(clearDemandSelection);
  }, [calculationId]);

  useEffect(() => {
    const timer = setTimeout(() => setSearch(query), 250);
    return () => clearTimeout(timer);
  }, [query]);

  if (!calculationId) return <p role="status">Esperando la publicación de mantenimiento…</p>;

  const scope = { calculationId, period };
  const onOpen = (padron: string) => onSelectVehicle(padron, calculationId);
  return (
    <section className="schedule-demand" aria-labelledby="schedule-demand-heading">
      <header className="schedule-section-heading">
        <h2 id="schedule-demand-heading">Demanda de repuestos</h2>
      </header>
      <DemandFilters view={view} query={query} period={period} />
      <DemandTabs view={view} onSelect={setView} />
      {view === 'products' ? (
        <DemandProducts scope={scope} search={search} onOpen={onOpen} />
      ) : (
        <DemandUnresolved scope={scope} search={search} onOpen={onOpen} />
      )}
    </section>
  );
}
