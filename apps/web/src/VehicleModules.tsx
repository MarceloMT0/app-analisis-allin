import type { CSSProperties } from 'react';
import { number, type VehicleSheetComponent } from './api';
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
