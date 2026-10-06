import { FilterToolbar } from './FilterToolbar';
import { SectionHeading, SummaryStrip } from './Visuals';
import { AlertTriangle, Boxes, BusFront, CalendarClock, CircleDollarSign } from 'lucide-react';
import { useViewState } from './navigation';
import { MultiSelectFilter } from './MultiSelectFilter';
import { useQuery } from '@tanstack/react-query';
import { useMemo } from 'react';
import { appApi, date, number } from './api';
import { Empty, ErrorBox } from './ui';
import './projection.css';

interface ProjectionLine {
  original_code: string;
  code: string;
  component: string;
  description: string;
  quantity: number | null;
  unit: string;
  estimated_cost: number | null;
  issues: string[];
}

interface ProjectionVehicle {
  padron: string;
  family: string;
  maintenance_type: string;
  target_odometer_km: number | null;
  remaining_km: number | null;
  daily_average_km: number | null;
  projected_date: string | null;
  within_horizon: boolean;
  issues: string[];
  lines: ProjectionLine[];
}

interface ProjectionPanel {
  rules_version: string;
  cutoff_date: string;
  horizon_days: number;
  vehicles: ProjectionVehicle[];
  demand: {
    code: string;
    component: string;
    unit: string;
    quantity: number;
    events: number;
    known_cost: number;
    missing_price_events: number;
    unresolved_code_events: number;
  }[];
  batch_key: string;
  calculated_at: string;
}

const money = (value: number) =>
  new Intl.NumberFormat('es-PE', { style: 'currency', currency: 'PEN' }).format(value);

export function Projection() {
  const [view, setView] = useViewState<'upcoming' | 'review'>('view', 'upcoming');
  const [family, setFamily] = useViewState<string[]>('family', []);
  const [query, setQuery] = useViewState('query', '');
  const result = useQuery({
    queryKey: ['preventive-projection'],
    queryFn: ({ signal }) => appApi<ProjectionPanel>('/proyeccion/preventiva', { signal }),
  });
  const data = result.data;
  const families = useMemo(
    () => [...new Set(data?.vehicles.map((item) => item.family) ?? [])].sort(),
    [data],
  );
  if (result.error) return <ErrorBox error={result.error} retry={() => void result.refetch()} />;
  if (!data) return <Empty title="Cargando proyección preventiva…" />;
  const upcoming = data.vehicles.filter((item) => item.within_horizon && !item.issues.length);
  const review = data.vehicles.filter((item) => item.issues.length);
  const visible = (view === 'upcoming' ? upcoming : review).filter(
    (item) =>
      (!family.length || family.includes(item.family)) &&
      (!query.trim() || item.padron.toLowerCase().includes(query.trim().toLowerCase())),
  );
  const missingPrices = data.demand.reduce((sum, item) => sum + item.missing_price_events, 0);
  const unresolvedCodes = data.demand.reduce((sum, item) => sum + item.unresolved_code_events, 0);
  const knownCost = data.demand.reduce((sum, item) => sum + item.known_cost, 0);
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
      </div>
      <SummaryStrip
        label="Resumen de proyección del lote completo"
        items={[
          {
            label: 'Vehículos con MP en el horizonte',
            icon: BusFront,
            value: number(upcoming.length),
          },
          {
            label: 'Vehículos por revisar',
            icon: AlertTriangle,
            value: number(review.length),
            tone: 'attention',
          },
          {
            label: 'Códigos con demanda · lote completo',
            icon: Boxes,
            value: number(data.demand.length),
          },
          {
            label: 'Costo referencial conocido',
            icon: CircleDollarSign,
            value: money(knownCost),
            hint: missingPrices
              ? `${number(missingPrices)} líneas sin costo (${number(unresolvedCodes)} con código por confirmar)`
              : 'Cobertura completa de precios',
          },
        ]}
      />
      <div className="projection-columns">
        <section className="projection-card">
          <SectionHeading icon={Boxes} title="Demanda por código">
            Se suman cantidades solo dentro de la misma unidad. No incluye stock ni compras en
            tránsito.
          </SectionHeading>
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
                {data.demand.map((item) => (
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
            {!data.demand.length && <p>No hay cantidades proyectables en este horizonte.</p>}
          </div>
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
              onClick={() => setView('upcoming')}
            >
              En 90 días
            </button>
            <button
              className={view === 'review' ? 'selected' : ''}
              aria-pressed={view === 'review'}
              onClick={() => setView('review')}
            >
              Revisar
            </button>
            <MultiSelectFilter
              label="Familia"
              ariaLabel="Filtrar familia"
              emptyLabel="Todas las familias"
              options={families.map((value) => ({ value, label: value }))}
              selected={family}
              onChange={setFamily}
            />
            <input
              aria-label="Buscar padrón"
              placeholder="Padrón"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </FilterToolbar>
          <div className="projection-vehicles">
            {visible.map((item) => (
              <details key={item.padron}>
                <summary>
                  <strong>
                    Padrón {item.padron} · {item.maintenance_type}
                  </strong>
                  <span>
                    {item.projected_date ? date(item.projected_date) : 'Fecha por revisar'}
                  </span>
                </summary>
                <p>
                  {item.family} · {number(item.remaining_km)} km restantes ·{' '}
                  {number(item.daily_average_km)} km/día
                </p>
                {item.issues.length > 0 && (
                  <p className="projection-issues">{item.issues.join(' · ')}</p>
                )}
                {item.lines.length > 0 && (
                  <ul>
                    {item.lines.map((line, index) => (
                      <li key={`${line.original_code}-${index}`}>
                        {line.code || line.original_code} · {line.component || line.description} ·{' '}
                        {number(line.quantity)} {line.unit}
                        {line.estimated_cost != null && ` · ${money(line.estimated_cost)}`}
                        {line.issues.length > 0 && <small> · {line.issues.join(' · ')}</small>}
                      </li>
                    ))}
                  </ul>
                )}
              </details>
            ))}
            {!visible.length && <p>No hay vehículos para estos filtros.</p>}
          </div>
        </section>
      </div>
      <p className="projection-note">
        El costo es referencial y no representa una compra ni una OT contable. La demanda histórica
        externa queda fuera de este primer corte.
      </p>
    </section>
  );
}
