import { kilometers } from './distanceFormat';
import { useEffect, useRef, type CSSProperties, type ReactNode } from 'react';
import { useViewState } from './navigation';
import { date, number, type VehicleSheetComponent } from './api';
import { Badge, Empty } from './ui';
import { fichaStateLabel as label } from './fichaLabels';

const attention = new Set(['Vencido', 'Proximo', 'Revisar']);
function systemAsset(name: string) {
  const value = name
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toUpperCase();
  if (value.includes('DIRECCION')) return 'direccion';
  if (value.includes('MOTOR')) return 'motor';
  if (value.includes('EMBRAGUE')) return 'embrague';
  if (value.includes('FRENO')) return 'frenos';
  if (value.includes('REFRIG')) return 'refrigeracion';
  if (value.includes('HIDR') || value.includes('ACEITE')) return 'hidraulico';
  if (value.includes('ELECTR')) return 'electrico';
  if (value.includes('NEUM')) return 'neumatico';
  if (value.includes('POLEA') || value.includes('FAJA')) return 'poleas-fajas';
  return 'otros-sistemas';
}
export function FichaAssetIcon({ name, className = '' }: { name: string; className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={`ficha-asset-icon ${className}`}
      style={{ '--asset-icon': `url('/assets/ficha-modular/${name}.svg')` } as CSSProperties}
    />
  );
}
type Group = {
  name: string;
  items: VehicleSheetComponent[];
  attentionCount: number;
  counts: { value: string; count: number }[];
};
export function VehicleSystemTiles({
  groups,
  onSelect,
}: {
  groups: Group[];
  onSelect: (name: string) => void;
}) {
  return (
    <div className="ficha-module-tiles" aria-label="Sistemas del vehículo">
      {groups.map((group) => (
        <button
          type="button"
          className="ficha-module-tile"
          key={group.name}
          onClick={() => onSelect(group.name)}
          aria-label={`Abrir sistema ${group.name}`}
        >
          <span className="ficha-module-symbol">
            <FichaAssetIcon name={systemAsset(group.name)} />
          </span>
          <span className="ficha-module-description">
            <strong>{group.name}</strong>
            <span>
              {number(group.items.length)} {group.items.length === 1 ? 'componente' : 'componentes'}
            </span>
            <span className="ficha-module-states">
              {group.counts
                .filter((entry) => !group.attentionCount || attention.has(entry.value))
                .map((entry) => (
                  <span
                    className={`badge ${entry.value === 'Vencido' ? 'red' : entry.value === 'Proximo' ? 'orange' : entry.value === 'Vigente' ? 'green' : 'neutral'}`}
                    key={entry.value}
                  >
                    {number(entry.count)} {label(entry.value)}
                  </span>
                ))}
            </span>
          </span>
          <FichaAssetIcon name="entrar" />
        </button>
      ))}
    </div>
  );
}
export function VehicleModules({
  groups,
  components,
  filtersActive,
  controls,
  onSelect,
  progressLabel,
}: {
  groups: Group[];
  components: VehicleSheetComponent[];
  filtersActive: boolean;
  controls: ReactNode;
  onSelect: (item: VehicleSheetComponent) => void;
  progressLabel: (item: VehicleSheetComponent) => string;
}) {
  const [focusedSystem, setFocusedSystem] = useViewState('focusedSystem', '');
  const focusedGroup = groups.find((group) => group.name === focusedSystem);
  const heading = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);
  useEffect(() => {
    if (moved.current) {
      heading.current?.focus();
      moved.current = false;
    }
  }, [focusedSystem]);
  const attentionItems = components.filter((item) => attention.has(item.state));
  const rows = focusedSystem
    ? (focusedGroup?.items ?? [])
    : filtersActive
      ? components
      : attentionItems;
  function focusSystem(value: string) {
    moved.current = true;
    setFocusedSystem(value);
  }
  return (
    <section className="ficha-modules-workspace">
      <header className="ficha-modules-heading">
        <div>
          {focusedSystem && (
            <button type="button" className="text-button" onClick={() => focusSystem('')}>
              <FichaAssetIcon name="volver" /> Todos los sistemas
            </button>
          )}
          <h2 ref={heading} tabIndex={-1}>
            {focusedSystem || 'Sistemas del vehículo'}
          </h2>
          <p>
            {focusedSystem
              ? 'Consulta los componentes y abre su evidencia.'
              : 'Elige un sistema para consultar sus componentes.'}
          </p>
        </div>
      </header>
      {controls}
      {!focusedSystem && <VehicleSystemTiles groups={groups} onSelect={focusSystem} />}
      <section
        className={`ficha-module-results ${!focusedSystem && !filtersActive ? 'attention-results' : ''}`}
        aria-label={
          focusedSystem
            ? 'Componentes del sistema'
            : filtersActive
              ? 'Resultados de componentes'
              : 'Componentes por atender'
        }
      >
        <header>
          <FichaAssetIcon
            name={
              focusedSystem ? systemAsset(focusedSystem) : filtersActive ? 'buscar' : 'atencion'
            }
          />
          <div>
            <h3>
              {focusedSystem
                ? 'Componentes del sistema'
                : filtersActive
                  ? 'Resultados de la búsqueda'
                  : 'Por atender en toda la ficha'}
            </h3>
            <p>
              {number(rows.length)} {rows.length === 1 ? 'componente' : 'componentes'}
              {!focusedSystem && !filtersActive ? ' · Vencidos, próximos o por revisar' : ''}
            </p>
          </div>
        </header>
        {!rows.length ? (
          <Empty
            title={
              focusedSystem && !focusedGroup
                ? 'Ese sistema no coincide con los filtros'
                : filtersActive
                  ? 'No hay componentes con esos filtros'
                  : 'Sin componentes por atender'
            }
          />
        ) : (
          <div className="ficha-module-list">
            {rows.map((item) => (
              <button
                type="button"
                className="ficha-module-row"
                key={`${item.system}-${item.component}`}
                aria-label={`Abrir componente ${item.component}`}
                onClick={() => onSelect(item)}
              >
                <span className="ficha-module-row-name">
                  <strong>{item.component}</strong>
                  <small>{item.last_codes.join(', ') || 'Sin código registrado'}</small>
                </span>
                <span className="ficha-module-row-system">
                  <FichaAssetIcon name={systemAsset(item.system)} />
                  {item.system || 'Sin sistema'}
                </span>
                <Badge>{label(item.state)}</Badge>
                <span className="ficha-module-row-progress">
                  {item.progress.distance_km != null && item.progress.frequency_km != null ? (
                    <>
                      <strong>{kilometers(item.progress.distance_km)} km</strong>
                      <small>de {kilometers(item.progress.frequency_km)} km</small>
                    </>
                  ) : (
                    <span>{progressLabel(item)}</span>
                  )}
                  {item.progress.percent != null && (
                    <span
                      className={`ficha-mini-progress state-${item.state.toLowerCase().replace(/\s/g, '-')}`}
                    >
                      <i style={{ width: `${item.progress.bar_percent ?? 0}%` }} />
                    </span>
                  )}
                </span>
                <span className="ficha-module-row-record">
                  {date(item.progress.evidence?.date)}
                  <small>{item.progress.evidence?.work_order || 'Sin OT'}</small>
                </span>
                <FichaAssetIcon name="entrar" />
              </button>
            ))}
          </div>
        )}
      </section>
    </section>
  );
}
