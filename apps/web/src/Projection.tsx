import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, Boxes, BusFront, CalendarClock, CircleDollarSign } from 'lucide-react';
import { FilterToolbar } from './FilterToolbar';
import { SectionHeading, SummaryStrip } from './Visuals';
import { MultiSelectFilter } from './MultiSelectFilter';
import { useViewState } from './navigation';
import { appApi, date, number } from './api';
import { Empty, ErrorBox } from './ui';
import './projection.css';
import { usePublicationState } from './publicationState';

interface Publication {
  batch_key: string;
  calculation_id: string;
  calculated_at: string;
}
interface Summary extends Publication {
  rules_version: string;
  cutoff_date: string;
  horizon_days: number;
  families: string[];
  upcoming_count: number;
  review_count: number;
  demand_count: number;
  known_cost: number;
  missing_price_events: number;
  unresolved_code_events: number;
}
interface Vehicle {
  padron: string;
  family: string;
  maintenance_type: string;
  projected_date: string | null;
  remaining_km: number | null;
  daily_average_km: number | null;
  issues: string[];
}
interface Line {
  original_code: string;
  code: string;
  component: string;
  description: string;
  quantity: number | null;
  unit: string;
  estimated_cost: number | null;
  issues: string[];
}
interface Demand {
  code: string;
  component: string;
  unit: string;
  quantity: number;
  events: number;
  known_cost: number;
  missing_price_events: number;
  unresolved_code_events: number;
}
interface Page<T> extends Publication {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}
const currency = new Intl.NumberFormat('es-PE', { style: 'currency', currency: 'PEN' });
const money = (value: number) => currency.format(value);
const base = '/proyeccion/preventiva';

function Pager({
  offset,
  total,
  size,
  busy,
  onChange,
}: {
  offset: number;
  total: number;
  size: number;
  busy: boolean;
  onChange: (offset: number) => void;
}) {
  if (total <= size) return null;
  return (
    <nav className="pagination" aria-label="Paginación">
      <button
        className="button"
        disabled={!offset || busy}
        onClick={() => onChange(Math.max(0, offset - size))}
      >
        Anterior
      </button>
      <span>
        {offset + 1}–{Math.min(offset + size, total)} de {total}
      </span>
      <button
        className="button"
        disabled={offset + size >= total || busy}
        onClick={() => onChange(offset + size)}
      >
        Siguiente
      </button>
    </nav>
  );
}

function VehicleLines({ padron, calculation }: { padron: string; calculation: string }) {
  const [offset, setOffset] = useState(0);
  const result = useQuery({
    queryKey: ['projection-lines', calculation, padron, offset],
    queryFn: ({ signal }) =>
      appApi<Page<Line>>(
        `${base}/vehiculos/${encodeURIComponent(padron)}?` +
          new URLSearchParams({ calculation_id: calculation, offset: String(offset) }),
        { signal },
      ),
    staleTime: Infinity,
  });
  if (result.error) return <ErrorBox error={result.error} retry={() => void result.refetch()} />;
  if (!result.data) return <p role="status">Cargando repuestos…</p>;
  return (
    <>
      <ul>
        {result.data.items.map((line, index) => (
          <li key={`${offset}-${index}`}>
            {line.code || line.original_code} · {line.component || line.description} ·{' '}
            {number(line.quantity)} {line.unit}
            {line.estimated_cost != null && ` · ${money(line.estimated_cost)}`}
            {line.issues.length > 0 && <small> · {line.issues.join(' · ')}</small>}
          </li>
        ))}
      </ul>
      {!result.data.total && <p>Sin repuestos proyectados.</p>}
      <Pager
        offset={offset}
        total={result.data.total}
        size={50}
        busy={result.isFetching}
        onChange={setOffset}
      />
    </>
  );
}

function VehicleRow({ item, calculation }: { item: Vehicle; calculation: string }) {
  const [open, setOpen] = useState(false);
  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        <strong>
          Padrón {item.padron} · {item.maintenance_type}
        </strong>
        <span>{item.projected_date ? date(item.projected_date) : 'Fecha por revisar'}</span>
      </summary>
      {open && (
        <>
          <p>
            {item.family} · {number(item.remaining_km)} km restantes ·{' '}
            {number(item.daily_average_km)} km/día
          </p>
          {!!item.issues.length && <p className="projection-issues">{item.issues.join(' · ')}</p>}
          <VehicleLines padron={item.padron} calculation={calculation} />
        </>
      )}
    </details>
  );
}

export function Projection() {
  const publication = usePublicationState();
  const [view, setView] = useViewState<'upcoming' | 'review'>('view', 'upcoming');
  const [family, setFamily] = useViewState<string[]>('family', []);
  const [query, setQuery] = useViewState('query', '');
  const [search, setSearch] = useState(query);
  const [offset, setOffset] = useViewState('offset', 0);
  const [demandOffset, setDemandOffset] = useViewState('demandOffset', 0);
  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(query);
      setOffset(0);
    }, 250);
    return () => clearTimeout(timer);
  }, [query]);
  const result = useQuery({
    queryKey: ['projection-summary'],
    queryFn: ({ signal }) => appApi<Summary>(`${base}/resumen`, { signal }),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  const calculation = result.data?.calculation_id;
  const vehicles = useQuery({
    queryKey: ['projection-vehicles', calculation, view, family, search, offset],
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({
        calculation_id: calculation!,
        view,
        query: search,
        offset: String(offset),
      });
      family.forEach((value) => params.append('family', value));
      return appApi<Page<Vehicle>>(`${base}/vehiculos?${params}`, { signal });
    },
    enabled: !!calculation,
    placeholderData: (previous) =>
      previous?.calculation_id === calculation ? previous : undefined,
    staleTime: Infinity,
  });
  const demand = useQuery({
    queryKey: ['projection-demand', calculation, demandOffset],
    queryFn: ({ signal }) =>
      appApi<Page<Demand>>(
        `${base}/demanda?` +
          new URLSearchParams({
            calculation_id: calculation!,
            offset: String(demandOffset),
          }),
        { signal },
      ),
    enabled: !!calculation,
    staleTime: Infinity,
  });
  if (result.error) return <ErrorBox error={result.error} retry={() => void result.refetch()} />;
  const data = result.data;
  if (!data) return <Empty title="Cargando proyección preventiva…" />;
  return (
    <section className="projection-view">
      <div className="projection-intro">
        <div>
          <h2>Demanda preventiva · próximos {data.horizon_days} días</h2>
          <p>
            Corte {date(data.cutoff_date)} · lote {data.batch_key}. Se proyecta solo el siguiente MP
            desde un registro real; la fecha es una estimación según recorrido reciente.
          </p>
        </div>
        {publication.data?.publications.preventive_status.calculation_id &&
          publication.data.publications.preventive_status.calculation_id !== calculation && (
            <span role="status">Hay una proyección nueva</span>
          )}
        <button
          className="button"
          disabled={result.isFetching}
          onClick={() => {
            setOffset(0);
            setDemandOffset(0);
            void result.refetch();
          }}
        >
          Actualizar
        </button>
      </div>
      <SummaryStrip
        label="Resumen de proyección del lote completo"
        items={[
          {
            label: 'Vehículos con MP en el horizonte',
            icon: BusFront,
            value: number(data.upcoming_count),
          },
          {
            label: 'Vehículos por revisar',
            icon: AlertTriangle,
            value: number(data.review_count),
            tone: 'attention',
          },
          {
            label: 'Códigos con demanda · lote completo',
            icon: Boxes,
            value: number(data.demand_count),
          },
          {
            label: 'Costo referencial conocido',
            icon: CircleDollarSign,
            value: money(data.known_cost),
            hint: data.missing_price_events
              ? `${number(data.missing_price_events)} líneas sin costo (${number(data.unresolved_code_events)} con código por confirmar)`
              : 'Cobertura completa de precios',
          },
        ]}
      />
      <div className="projection-grid">
        <section className="projection-card">
          <SectionHeading icon={Boxes} title="Demanda agregada">
            Cantidades agrupadas por código y unidad · lote completo.
          </SectionHeading>
          {demand.error && <ErrorBox error={demand.error} retry={() => void demand.refetch()} />}
          <div className="projection-table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Código nuevo o pendiente</th>
                  <th>Componente</th>
                  <th>Cantidad</th>
                  <th>MP</th>
                  <th>Costo conocido</th>
                </tr>
              </thead>
              <tbody>
                {demand.data?.items.map((item) => (
                  <tr key={`${item.code}|${item.unit}`}>
                    <td>
                      {item.code}
                      {item.unresolved_code_events > 0 && <small> · por confirmar</small>}
                    </td>
                    <td>{item.component || '—'}</td>
                    <td>
                      {number(item.quantity)} {item.unit}
                    </td>
                    <td>{number(item.events)}</td>
                    <td>
                      {money(item.known_cost)}
                      {item.missing_price_events > 0 && <small> · incompleto</small>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {demand.data?.total === 0 && <p>No hay cantidades proyectables en este horizonte.</p>}
          </div>
          <Pager
            offset={demandOffset}
            total={demand.data?.total ?? 0}
            size={50}
            busy={demand.isFetching}
            onChange={setDemandOffset}
          />
        </section>
        <section className="projection-card">
          <SectionHeading icon={CalendarClock} title="Próximos mantenimientos">
            Los filtros de familia y búsqueda solo acotan la lista de vehículos. La demanda
            corresponde al lote completo.
          </SectionHeading>
          <FilterToolbar className="projection-filters">
            <button
              className={view === 'upcoming' ? 'selected' : ''}
              aria-pressed={view === 'upcoming'}
              onClick={() => {
                setView('upcoming');
                setOffset(0);
              }}
            >
              En 90 días
            </button>
            <button
              className={view === 'review' ? 'selected' : ''}
              aria-pressed={view === 'review'}
              onClick={() => {
                setView('review');
                setOffset(0);
              }}
            >
              Revisar
            </button>
            <MultiSelectFilter
              label="Familia"
              ariaLabel="Filtrar familia"
              emptyLabel="Todas las familias"
              options={data.families.map((value) => ({ value, label: value }))}
              selected={family}
              onChange={(value) => {
                setFamily(value);
                setOffset(0);
              }}
            />
            <input
              aria-label="Buscar padrón"
              placeholder="Padrón"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </FilterToolbar>
          {vehicles.error && (
            <ErrorBox error={vehicles.error} retry={() => void vehicles.refetch()} />
          )}
          <div className="projection-vehicles" aria-busy={vehicles.isFetching}>
            {vehicles.data?.items.map((item) => (
              <VehicleRow
                key={`${calculation}:${item.padron}`}
                item={item}
                calculation={calculation!}
              />
            ))}
            {vehicles.data?.total === 0 && <p>No hay vehículos para estos filtros.</p>}
          </div>
          <Pager
            offset={offset}
            total={vehicles.data?.total ?? 0}
            size={25}
            busy={vehicles.isFetching}
            onChange={setOffset}
          />
        </section>
      </div>
      <p className="projection-note">
        El costo es referencial y no representa una compra ni una OT contable. La demanda histórica
        externa queda fuera de este primer corte.
      </p>
    </section>
  );
}
