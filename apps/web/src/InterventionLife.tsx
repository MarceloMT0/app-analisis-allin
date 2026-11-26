import { useId, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Check } from 'lucide-react';
import { appApi, number } from './api';
import { kilometers } from './distanceFormat';
import {
  interventionFrequencies,
  interventionPath,
  type FrequencyRow,
  type Work,
} from './InterventionModel';
import { ErrorBox } from './ui';

type EditWork = (values: Partial<Work>) => void;
const noRows: FrequencyRow[] = [];
const conditions = [
  { value: 'repair', label: 'Reparación' },
  { value: 'new', label: 'Reemplazo nuevo' },
] as const;

function useLifeReference(item: Work, selected: string[]) {
  return useQuery({
    queryKey: ['intervention-references', item.component, item.system, item.code, selected],
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({
        component: item.component,
        system: item.system,
        code: item.code,
      });
      selected.forEach((padron) => params.append('padron', padron));
      return appApi<{ items: FrequencyRow[] }>(interventionPath + '/frecuencias?' + params, {
        signal,
      });
    },
    enabled: Boolean(item.component && selected.length),
    staleTime: 30000,
  });
}

type Preview = ReturnType<typeof useLifeReference>;
function InterventionCondition({
  condition,
  onChange,
}: {
  condition: Work['condition'];
  onChange: EditWork;
}) {
  const name = useId();
  return (
    <fieldset className="intervention-type">
      <legend>
        Tipo de trabajo
        <span className="intervention-required" aria-hidden="true" />
      </legend>
      {conditions.map((option) => {
        const selected = condition === option.value;
        return (
          <label className={selected ? 'selected' : ''} key={option.value}>
            <input
              type="radio"
              required
              name={name}
              value={option.value}
              checked={selected}
              onChange={() => onChange({ condition: option.value })}
            />
            {selected && <Check size={18} aria-hidden="true" />}
            {option.label}
          </label>
        );
      })}
    </fieldset>
  );
}

function CustomLife({ value, onChange }: { value: number | null; onChange: EditWork }) {
  return (
    <label>
      <span>
        Vida personalizada (km)
        <span className="intervention-required" aria-hidden="true" />
      </span>
      <input
        type="number"
        min="1"
        max="10000000"
        step="any"
        required
        value={value ?? ''}
        onChange={(event) =>
          onChange({ life_km: event.target.value ? Number(event.target.value) : null })
        }
      />
    </label>
  );
}

function automaticLifeText(
  item: Work,
  selected: string[],
  preview: Preview,
  value: number | null,
  missing: boolean,
  count: number,
) {
  if (!item.component) return 'Selecciona un componente';
  if (!selected.length) return 'Selecciona un padrón de referencia';
  if (preview.isFetching) return 'Calculando…';
  if (preview.error) return 'No se pudo calcular';
  if (value != null) return kilometers(value) + ' km';
  if (missing) return 'Sin frecuencia configurada';
  return count ? 'Según cada padrón' : 'Sin datos de frecuencia';
}

function FrequencyReference({ value, variable }: { value: number | null; variable: boolean }) {
  const rendered = value != null ? kilometers(value) + ' km' : variable ? 'Según cada padrón' : '—';
  return (
    <div className="intervention-frequency">
      <span className="filter-label">Frecuencia del componente</span>
      <strong>{rendered}</strong>
    </div>
  );
}

function FrequencyByVehicle({
  rows,
  condition,
}: {
  rows: FrequencyRow[];
  condition: Work['condition'];
}) {
  const key = condition === 'new' ? 'new_km' : 'repair_km';
  return (
    <ul className="intervention-frequency-list">
      {rows.map((row) => (
        <li key={row.padron}>
          Padrón {row.padron}:{' '}
          {row[key] == null ? 'Indicar km personalizados' : number(row[key]) + ' km'}
        </li>
      ))}
    </ul>
  );
}

function LifeReferenceHelp({
  rows,
  value,
  missing,
  condition,
  preview,
}: {
  rows: FrequencyRow[];
  value: number | null;
  missing: boolean;
  condition: Work['condition'];
  preview: Preview;
}) {
  const variable = !preview.isFetching && !missing && value == null && rows.length > 1;
  return (
    <>
      {missing && (
        <p className="intervention-inline-note">
          Define la frecuencia en Catálogo o personaliza los km.
        </p>
      )}
      {variable && <FrequencyByVehicle rows={rows} condition={condition} />}
      {preview.error && <ErrorBox error={preview.error} retry={() => void preview.refetch()} />}
    </>
  );
}

export function InterventionLife({
  item,
  selected,
  onChange,
}: {
  item: Work;
  selected: string[];
  onChange: EditWork;
}) {
  const [custom, setCustom] = useState(item.life_km !== null);
  const preview = useLifeReference(item, selected);
  const rows = preview.data?.items ?? noRows;
  const summary = useMemo(() => interventionFrequencies(rows), [rows]);
  const { uniform: automatic, missing } = summary[item.condition === 'new' ? 'new' : 'repair'];
  function toggleLife() {
    onChange({ life_km: custom ? null : automatic });
    setCustom(!custom);
  }
  return (
    <>
      <InterventionCondition condition={item.condition} onChange={onChange} />
      <div className="intervention-life-strip">
        <div className="intervention-life">
          {custom ? (
            <CustomLife value={item.life_km} onChange={onChange} />
          ) : (
            <div>
              <span className="filter-label">Vida asignada</span>
              <strong aria-live="polite">
                {automaticLifeText(item, selected, preview, automatic, missing, rows.length)}
              </strong>
            </div>
          )}
        </div>
        <FrequencyReference
          value={summary.new.uniform}
          variable={Boolean(selected.length) && rows.length > 1}
        />
        <button type="button" className="text-button" onClick={toggleLife}>
          {custom ? 'Usar automática' : 'Personalizar km'}
        </button>
      </div>
      {!custom && (
        <LifeReferenceHelp
          rows={rows}
          value={automatic}
          missing={missing}
          condition={item.condition}
          preview={preview}
        />
      )}
    </>
  );
}
