import { kilometers } from './distanceFormat';
import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Plus, X } from 'lucide-react';
import { ErrorBox, Modal } from './ui';
import type { ComponentVariant, TechnicalCatalog, TechnicalCondition } from './technicalApi';
import { workspaceApi, type FrequencyException, type WorkspaceData } from './componentWorkspaceApi';
import { MultiSelectFilter } from './MultiSelectFilter';

export function frequencyConditions(conditions: TechnicalCondition[], catalog?: TechnicalCatalog) {
  return conditions
    .map((c) => {
      const label =
        catalog?.attributes.find((a) => a.key === c.attribute)?.label ??
        (c.attribute === 'padron' ? 'Padrón' : c.attribute);
      return (
        label +
        ': ' +
        c.values.map((id) => catalog?.values.find((v) => v.id === id)?.label ?? id).join(' o ')
      );
    })
    .join(' · ');
}

function frequencyExceptionId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');
  return [
    hex.slice(0, 8),
    hex.slice(8, 12),
    hex.slice(12, 16),
    hex.slice(16, 20),
    hex.slice(20),
  ].join('-');
}

export function WorkspaceFrequencyException({
  component,
  system,
  variant,
  item,
  rules,
  workspace,
  catalog,
  code,
  busy,
  error,
  onClose,
  onSave,
}: {
  component: string;
  system: string;
  variant: ComponentVariant | null;
  item: FrequencyException | null;
  rules: FrequencyException[];
  workspace: WorkspaceData;
  catalog: TechnicalCatalog;
  code?: string;
  busy: boolean;
  error: Error | null;
  onClose: () => void;
  onSave: (rules: FrequencyException[]) => Promise<unknown>;
}) {
  const [id] = useState(() => item?.id ?? frequencyExceptionId());
  const [conditions, setConditions] = useState<TechnicalCondition[]>(
    item?.conditions ?? [{ attribute: 'gearbox_make', values: [] }],
  );
  const [km, setKm] = useState(
    String(item?.frequency_km ?? workspace.frequency_results[variant?.id ?? 'component']?.km ?? ''),
  );
  const [offset, setOffset] = useState(0);
  const draft: FrequencyException = { id, conditions, frequency_km: Number(km) };
  const next = [...rules.filter((r) => r.id !== id), draft];
  const valid =
    Number.isFinite(Number(km)) &&
    Number(km) > 0 &&
    Number(km) <= 10000000 &&
    conditions.every((c) => c.values.length);
  const signature = JSON.stringify([next, workspace.settings.version, variant?.version]);
  const preview = useMutation({
    mutationFn: ({ pageOffset }: { pageOffset: number; signature: string }) =>
      workspaceApi<{
        items: { padron: string; km: number | null; origin: string; reason: string }[];
        total: number;
        batch_key: string;
      }>('/frecuencias/simular', {
        method: 'POST',
        body: JSON.stringify({
          component,
          system,
          action: 'frequency_exceptions',
          scope: variant ? 'variant' : 'component',
          code,
          variant_id: variant?.id,
          variant_expected_version: variant?.version,
          expected_version: workspace.settings.version,
          frequency_exceptions: next,
          offset: pageOffset,
          limit: 25,
        }),
      }),
    retry: false,
  });
  const changed = () => {
    preview.reset();
    setOffset(0);
  };
  return (
    <Modal
      title={item ? 'Editar excepción' : 'Nueva excepción'}
      description={variant?.name ?? 'Frecuencia general'}
      open
      onClose={onClose}
      busy={busy}
    >
      <form
        className="cw-exception-form"
        onSubmit={async (e) => {
          e.preventDefault();
          if (!valid) return;
          try {
            await onSave(next);
            onClose();
          } catch {
            /* retain draft */
          }
        }}
      >
        {conditions.map((condition, index) => (
          <div className="cw-exception-condition" key={index}>
            <label>
              {index ? 'Y' : 'Cuando'}
              <select
                aria-label={'Característica ' + (index + 1)}
                value={condition.attribute}
                onChange={(e) => {
                  setConditions(
                    conditions.map((c, i) =>
                      i === index ? { attribute: e.target.value, values: [] } : c,
                    ),
                  );
                  changed();
                }}
              >
                {catalog.attributes
                  .filter((a) => a.key !== 'family')
                  .map((a) => (
                    <option
                      key={a.key}
                      value={a.key}
                      disabled={
                        a.key !== condition.attribute &&
                        conditions.some((c) => c.attribute === a.key)
                      }
                    >
                      {a.label}
                    </option>
                  ))}
                <option
                  value="padron"
                  disabled={
                    condition.attribute !== 'padron' &&
                    conditions.some((c) => c.attribute === 'padron')
                  }
                >
                  Padrón
                </option>
              </select>
            </label>
            {condition.attribute === 'padron' ? (
              <label>
                Es
                <input
                  aria-label={'Valores ' + (index + 1)}
                  value={condition.values.join(', ')}
                  placeholder="2001, 2002"
                  onChange={(e) => {
                    setConditions(
                      conditions.map((c, i) =>
                        i === index
                          ? {
                              ...c,
                              values: e.target.value
                                .split(',')
                                .map((v) => v.trim())
                                .filter(Boolean),
                            }
                          : c,
                      ),
                    );
                    changed();
                  }}
                />
              </label>
            ) : (
              <MultiSelectFilter
                label="Es"
                ariaLabel={'Valores ' + (index + 1)}
                emptyLabel="Seleccionar…"
                options={catalog.values
                  .filter((v) => v.attribute === condition.attribute)
                  .map((v) => ({ value: v.id, label: v.label }))}
                selected={condition.values}
                onChange={(values) => {
                  setConditions(conditions.map((c, i) => (i === index ? { ...c, values } : c)));
                  changed();
                }}
              />
            )}
            <button
              type="button"
              className="icon-button"
              disabled={conditions.length === 1 || busy}
              aria-label={'Quitar condición ' + (index + 1)}
              onClick={() => {
                setConditions(conditions.filter((_, i) => i !== index));
                changed();
              }}
            >
              <X size={16} />
            </button>
          </div>
        ))}
        <button
          type="button"
          className="text-button"
          disabled={conditions.length >= 15 || busy}
          onClick={() => {
            const attribute = [...catalog.attributes.map((a) => a.key), 'padron'].find(
              (a) => !conditions.some((c) => c.attribute === a),
            );
            if (attribute) setConditions([...conditions, { attribute, values: [] }]);
            changed();
          }}
        >
          <Plus size={15} />
          Añadir condición
        </button>
        <label className="cw-exception-distance">
          Cambiar cada
          <div className="cw-unit-input">
            <input
              aria-label="Frecuencia de la excepción"
              type="number"
              value={km}
              min="1"
              max="10000000"
              step="any"
              required
              onChange={(e) => {
                setKm(e.target.value);
                changed();
              }}
            />
            <span>km</span>
          </div>
        </label>
        {code && (
          <details className="cw-exception-preview">
            <summary>Vista previa por vehículo</summary>
            <button
              type="button"
              className="button secondary"
              disabled={!valid || preview.isPending || busy}
              onClick={() => preview.mutate({ pageOffset: offset, signature })}
            >
              {preview.isPending ? 'Calculando…' : 'Ver frecuencia'}
            </button>
            {preview.error && <ErrorBox error={preview.error} />}
            {preview.data && preview.variables?.signature === signature && (
              <>
                <div className="cw-exception-results">
                  {preview.data.items.map((row) => (
                    <div key={row.padron}>
                      <strong>{row.padron}</strong>
                      <span>
                        {row.km != null ? kilometers(row.km) + ' km' : row.reason || 'Sin definir'}
                      </span>
                      <small>
                        {row.origin === 'exception'
                          ? 'Excepción'
                          : row.origin === 'variant'
                            ? 'Variante'
                            : row.origin === 'component'
                              ? 'General'
                              : ''}
                      </small>
                    </div>
                  ))}
                </div>
                <div className="cw-preview-pages">
                  <button
                    type="button"
                    className="text-button"
                    disabled={!offset || preview.isPending}
                    onClick={() => {
                      setOffset(offset - 25);
                      preview.mutate({ pageOffset: offset - 25, signature });
                    }}
                  >
                    Anterior
                  </button>
                  <small>
                    {preview.data.total ? offset + 1 : 0}–
                    {Math.min(offset + 25, preview.data.total)} de {preview.data.total}
                  </small>
                  <button
                    type="button"
                    className="text-button"
                    disabled={offset + 25 >= preview.data.total || preview.isPending}
                    onClick={() => {
                      setOffset(offset + 25);
                      preview.mutate({ pageOffset: offset + 25, signature });
                    }}
                  >
                    Siguiente
                  </button>
                </div>
              </>
            )}
          </details>
        )}
        {error && <ErrorBox error={error} />}
        <div className="cw-exception-actions">
          <button type="button" className="button secondary" disabled={busy} onClick={onClose}>
            Cancelar
          </button>
          <button className="button primary" disabled={!valid || busy}>
            Guardar excepción
          </button>
        </div>
      </form>
    </Modal>
  );
}
