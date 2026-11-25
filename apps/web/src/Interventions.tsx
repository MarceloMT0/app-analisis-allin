import { kilometers } from './distanceFormat';
import { useEffect, useId, useRef, useState } from 'react';
import { BusFront, Check, FileText, Layers, Plus, Wrench } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ApiError, appApi, date, number } from './api';
import { useDraft } from './NavigationGuard';
import { requestNavigation } from './navigationBlocker';
import { ErrorBox, Modal } from './ui';
import { InterventionPicker } from './InterventionPicker';
import './styles/Interventions.css';

type Work = {
  component: string;
  system: string;
  code: string;
  condition: 'new' | 'repair';
  quantity: number;
  life_km: number | null;
  notes: string;
};
export type Campaign = { id: string; name: string; notes: string; items: Work[]; version: number };
export type RecordRow = Work & {
  id: string;
  campaign_name: string;
  campaign_id?: string | null;
  padron: string;
  performed_on: string;
  odometer_km: number;
  is_active: boolean;
  version: number;
  base_frequency_km?: number | null;
  updated_at?: string;
};
type Vehicle = { padron: string; performed_on: string; odometer_km: string | null };
type OdometerReference = { odometer_km: number | null; reading_date: string | null };
const odometerKey = (vehicle: Vehicle) => [
  'intervention-odometer',
  vehicle.padron,
  vehicle.performed_on,
];
type Scope = {
  component: string;
  system: string;
  codes: string[];
  products?: { code: string; description: string }[];
};
type Initial = {
  padron?: string;
  component?: string;
  system?: string;
  baseFrequency?: number | null;
};
const root = '/ficha/intervenciones';
const today = () =>
  new Intl.DateTimeFormat('en-CA', {
    timeZone: 'America/Lima',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());
const blankWork = (): Work => ({
  component: '',
  system: '',
  code: '',
  condition: 'repair',
  quantity: 1,
  life_km: null,
  notes: '',
});

function InterventionVehicleFields({
  vehicle,
  options,
  onChange,
  onRemove,
}: {
  vehicle: Vehicle;
  options: { padron: string; family: string }[];
  onChange: (values: Partial<Vehicle>) => void;
  onRemove?: () => void;
}) {
  const reading = useQuery({
    queryKey: odometerKey(vehicle),
    queryFn: ({ signal }) =>
      appApi<OdometerReference>(
        root +
          '/kilometraje?' +
          new URLSearchParams({
            padron: vehicle.padron,
            performed_on: vehicle.performed_on,
          }),
        { signal },
      ),
    enabled: Boolean(vehicle.padron && vehicle.performed_on),
    staleTime: 30000,
  });
  const manual = vehicle.odometer_km !== null;
  const [editing, setEditing] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => setEditing(false), [vehicle.padron, vehicle.performed_on]);
  return (
    <article className="intervention-bus-card">
      <InterventionPicker
        label="Padrón"
        required
        value={vehicle.padron}
        options={options.map((row) => ({
          value: row.padron,
          label: row.padron,
          detail: row.family,
        }))}
        onChange={(padron) => onChange({ padron, odometer_km: null })}
        placeholder="Buscar padrón…"
      />
      <label>
        <span>
          Fecha
          <span className="intervention-required" aria-hidden="true" />
        </span>
        <input
          type="date"
          required
          max={today()}
          value={vehicle.performed_on}
          onChange={(event) => onChange({ performed_on: event.target.value, odometer_km: null })}
        />
      </label>
      <div className="intervention-odometer">
        <label>
          <span>
            Kilometraje
            <span className="intervention-required" aria-hidden="true" />
          </span>
          <input
            ref={input}
            aria-label="Kilometraje al intervenir"
            type="number"
            min="0"
            max="100000000"
            step="any"
            required
            readOnly={!editing && !manual && reading.data?.odometer_km != null}
            value={
              vehicle.odometer_km ??
              (reading.data?.odometer_km == null ? '' : Math.round(reading.data.odometer_km))
            }
            onChange={(event) => onChange({ odometer_km: event.target.value })}
          />
        </label>
        <div className="intervention-odometer-status">
          <small className="muted" role="status">
            {manual
              ? 'Kilometraje personalizado'
              : reading.isFetching
                ? 'Buscando kilometraje…'
                : reading.data?.reading_date
                  ? 'Automático · ' + date(reading.data.reading_date)
                  : vehicle.padron && !reading.error
                    ? 'Sin lectura para esta fecha. Indica el kilometraje.'
                    : ''}
          </small>
          {manual ? (
            <button
              type="button"
              className="text-button"
              onClick={() => {
                setEditing(false);
                onChange({ odometer_km: null });
              }}
            >
              Usar km importados
            </button>
          ) : (
            reading.data?.odometer_km != null &&
            !editing && (
              <button
                type="button"
                className="text-button"
                onClick={() => {
                  setEditing(true);
                  input.current?.focus();
                }}
              >
                Editar
              </button>
            )
          )}
        </div>
        {reading.error && !manual && (
          <ErrorBox error={reading.error} retry={() => void reading.refetch()} />
        )}
      </div>
      {onRemove && (
        <button className="text-button" type="button" onClick={onRemove}>
          Quitar padrón
        </button>
      )}
    </article>
  );
}

function InterventionLife({
  item,
  padrones,
  onChange,
}: {
  item: Work;
  padrones: string[];
  onChange: (values: Partial<Work>) => void;
}) {
  const [custom, setCustom] = useState(item.life_km !== null);
  const selected = [...new Set(padrones)].sort();
  const preview = useQuery({
    queryKey: ['intervention-references', item.component, item.system, item.code, selected],
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({
        component: item.component,
        system: item.system,
        code: item.code,
      });
      selected.forEach((padron) => params.append('padron', padron));
      return appApi<{
        items: { padron: string; new_km: number | null; repair_km: number | null }[];
      }>(root + '/frecuencias?' + params, { signal });
    },
    enabled: Boolean(item.component && selected.length),
    staleTime: 30000,
  });
  const rows = preview.data?.items ?? [];
  const uniform = (key: 'new_km' | 'repair_km') =>
    rows.length && rows.every((r) => r[key] === rows[0][key]) ? rows[0][key] : null;
  const key = item.condition === 'new' ? 'new_km' : 'repair_km';
  const automatic = uniform(key);
  const missingFrequency = rows.length > 0 && rows.every((r) => r[key] == null);
  const radioName = useId();
  return (
    <>
      <fieldset className="intervention-type">
        <legend>
          Tipo de trabajo
          <span className="intervention-required" aria-hidden="true" />
        </legend>
        {(
          [
            { value: 'repair', label: 'Reparación' },
            { value: 'new', label: 'Reemplazo nuevo' },
          ] as const
        ).map((option) => (
          <label className={item.condition === option.value ? 'selected' : ''} key={option.value}>
            <input
              type="radio"
              required
              name={radioName}
              value={option.value}
              checked={item.condition === option.value}
              onChange={() => onChange({ condition: option.value })}
            />
            {item.condition === option.value && <Check size={18} aria-hidden="true" />}
            {option.label}
          </label>
        ))}
      </fieldset>
      <div className="intervention-life-strip">
        <div className="intervention-life">
          {custom ? (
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
                value={item.life_km ?? ''}
                onChange={(event) =>
                  onChange({ life_km: event.target.value ? Number(event.target.value) : null })
                }
              />
            </label>
          ) : (
            <div>
              <span className="filter-label">Vida asignada</span>
              <strong aria-live="polite">
                {!item.component
                  ? 'Selecciona un componente'
                  : !selected.length
                    ? 'Selecciona un padrón de referencia'
                    : preview.isFetching
                      ? 'Calculando…'
                      : preview.error
                        ? 'No se pudo calcular'
                        : automatic != null
                          ? kilometers(automatic) + ' km'
                          : missingFrequency
                            ? 'Sin frecuencia configurada'
                            : rows.length
                              ? 'Según cada padrón'
                              : 'Sin datos de frecuencia'}
              </strong>
            </div>
          )}
        </div>
        <div className="intervention-frequency">
          <span className="filter-label">Frecuencia del componente</span>
          <strong>
            {uniform('new_km') != null
              ? kilometers(uniform('new_km')) + ' km'
              : selected.length && rows.length > 1
                ? 'Según cada padrón'
                : '—'}
          </strong>
        </div>
        <button
          type="button"
          className="text-button"
          onClick={() => {
            if (custom) {
              onChange({ life_km: null });
              setCustom(false);
            } else {
              onChange({ life_km: automatic });
              setCustom(true);
            }
          }}
        >
          {custom ? 'Usar automática' : 'Personalizar km'}
        </button>
      </div>
      {missingFrequency && !custom && (
        <p className="intervention-inline-note">
          Define la frecuencia en Catálogo o personaliza los km.
        </p>
      )}
      {!preview.isFetching &&
        !missingFrequency &&
        automatic == null &&
        rows.length > 1 &&
        !custom && (
          <ul className="intervention-frequency-list">
            {rows.map((row) => (
              <li key={row.padron}>
                Padrón {row.padron}:{' '}
                {row[key] == null ? 'Indicar km personalizados' : number(row[key]) + ' km'}
              </li>
            ))}
          </ul>
        )}
      {preview.error && !custom && (
        <ErrorBox error={preview.error} retry={() => void preview.refetch()} />
      )}
    </>
  );
}

export function InterventionForm({
  initial = {},
  campaign,
  editCampaign = false,
  workPresentation = false,
  onSaved,
  onClose,
}: {
  initial?: Initial;
  campaign?: Campaign;
  editCampaign?: boolean;
  workPresentation?: boolean;
  onSaved?: (campaign?: Campaign) => void;
  onClose: () => void;
}) {
  const client = useQueryClient();
  const registeringCampaign = Boolean(campaign && !editCampaign);
  const [adjustingWorks, setAdjustingWorks] = useState(false);
  const compact = registeringCampaign && !adjustingWorks;
  const workHeading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (adjustingWorks) workHeading.current?.focus();
  }, [adjustingWorks]);
  const [requestId] = useState(() => crypto.randomUUID());
  const [name, setName] = useState(campaign?.name ?? '');
  const [notes, setNotes] = useState(editCampaign ? (campaign?.notes ?? '') : '');
  const [items, setItems] = useState<Work[]>(
    campaign?.items.map((item) => ({ ...item, quantity: item.quantity ?? 1 })) ?? [
      { ...blankWork(), component: initial.component ?? '', system: initial.system ?? '' },
    ],
  );
  const [vehicles, setVehicles] = useState<Vehicle[]>([
    { padron: initial.padron ?? '', performed_on: today(), odometer_km: null },
  ]);
  const contents = JSON.stringify({ name, notes, items, vehicles });
  const original = useRef(contents);
  const releaseDraft = useDraft(contents !== original.current);
  const close = () =>
    requestNavigation(() => {
      releaseDraft();
      onClose();
    });
  const options = useQuery({
    queryKey: ['intervention-options'],
    queryFn: ({ signal }) =>
      appApi<{ components: Scope[]; vehicles: { padron: string; family: string }[] }>(
        root + '/opciones',
        { signal },
      ),
  });
  const save = useMutation({
    mutationFn: () => {
      if (
        !options.data ||
        items.some(
          (item) =>
            !options.data.components.some(
              (scope) => scope.component === item.component && scope.system === item.system,
            ),
        )
      )
        throw new Error('Selecciona un componente del catálogo para cada trabajo.');
      if (
        !editCampaign &&
        vehicles.some(
          (vehicle) => !options.data.vehicles.some((row) => row.padron === vehicle.padron),
        )
      )
        throw new Error('Selecciona un padrón de la lista para cada bus.');
      return appApi<Campaign | { items: RecordRow[] }>(
        editCampaign ? root + '/campanas' + (campaign ? '/' + campaign.id : '') : root,
        {
          method: editCampaign && campaign ? 'PUT' : 'POST',
          body: JSON.stringify(
            editCampaign
              ? { name, notes, items, expected_version: campaign?.version }
              : {
                  request_id: requestId,
                  campaign_id: campaign?.id,
                  campaign_version: campaign?.version,
                  items,
                  notes,
                  vehicles: vehicles.map((v) => {
                    const km =
                      v.odometer_km ??
                      client.getQueryData<OdometerReference>(odometerKey(v))?.odometer_km;
                    if (km === '' || km == null)
                      throw new Error('Indica el kilometraje de cada padrón.');
                    return { ...v, odometer_km: Number(km) };
                  }),
                },
          ),
        },
      );
    },
    retry: false,
    onSuccess: async (result) => {
      await client.invalidateQueries({ queryKey: ['interventions'] });
      await client.invalidateQueries({ queryKey: ['publication-state'] });
      releaseDraft();
      onClose();
      onSaved?.('id' in result ? result : undefined);
    },
  });
  const updateItem = (i: number, values: Partial<Work>) =>
    setItems((all) => all.map((r, j) => (i === j ? { ...r, ...values } : r)));
  const invalidProduct =
    options.data &&
    items.some(
      (item) =>
        item.code &&
        !options.data.components
          .find((scope) => scope.component === item.component && scope.system === item.system)
          ?.codes.includes(item.code),
    );
  return (
    <Modal
      open
      description={registeringCampaign ? (campaign?.name ?? '') : ''}
      wide={!compact}
      layer={2}
      className={compact ? 'intervention-editor intervention-editor-quick' : 'intervention-editor'}
      title={
        editCampaign
          ? campaign
            ? 'Editar campaña'
            : 'Nueva campaña'
          : registeringCampaign
            ? 'Registrar en campaña'
            : workPresentation
              ? 'Registrar trabajo'
              : 'Registrar intervención'
      }
      onClose={close}
      busy={save.isPending}
    >
      <form
        className="form intervention-form"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate();
        }}
      >
        {options.error && (
          <div className="intervention-form-notice">
            <ErrorBox error={options.error} retry={() => void options.refetch()} />
          </div>
        )}
        {save.error && (
          <div className="intervention-form-notice">
            <ErrorBox error={save.error} />
          </div>
        )}
        <fieldset className="intervention-editor-layout" disabled={save.isPending || !options.data}>
          <aside className="intervention-editor-buses">
            {!compact && (
              <h3>
                {editCampaign ? (
                  <Layers size={22} aria-hidden="true" />
                ) : (
                  <BusFront size={23} aria-hidden="true" />
                )}
                {editCampaign ? 'Campaña' : vehicles.length > 1 ? 'Buses' : 'Bus'}
              </h3>
            )}
            {editCampaign ? (
              <>
                <label>
                  <span>
                    Nombre de la campaña
                    <span className="intervention-required" aria-hidden="true" />
                  </span>
                  <input
                    required
                    maxLength={200}
                    value={name}
                    onChange={(event) => setName(event.target.value)}
                  />
                </label>
                <InterventionPicker
                  label="Padrón de referencia (opcional)"
                  value={vehicles[0].padron}
                  placeholder="Seleccionar padrón…"
                  options={[
                    { value: '', label: 'Sin padrón de referencia' },
                    ...(options.data?.vehicles ?? []).map((row) => ({
                      value: row.padron,
                      label: row.padron,
                      detail: row.family,
                    })),
                  ]}
                  onChange={(padron) => setVehicles((all) => [{ ...all[0], padron }])}
                />
              </>
            ) : (
              <>
                {vehicles.map((vehicle, index) => (
                  <InterventionVehicleFields
                    key={index}
                    vehicle={vehicle}
                    options={options.data?.vehicles ?? []}
                    onChange={(values) =>
                      setVehicles((all) =>
                        all.map((row, i) => (i === index ? { ...row, ...values } : row)),
                      )
                    }
                    onRemove={
                      vehicles.length > 1
                        ? () => setVehicles((all) => all.filter((_, i) => i !== index))
                        : undefined
                    }
                  />
                ))}
                <button
                  type="button"
                  className="text-button intervention-add"
                  onClick={() =>
                    setVehicles((all) => [
                      ...all,
                      { padron: '', performed_on: today(), odometer_km: null },
                    ])
                  }
                >
                  <Plus size={17} />
                  Añadir bus
                </button>
              </>
            )}
          </aside>
          {compact ? (
            <div className="intervention-quick-template">
              {invalidProduct ? (
                <p className="notice error" role="alert">
                  Hay un producto retirado en la campaña. Ajusta los trabajos para continuar.
                </p>
              ) : (
                <p>
                  {items.length === 1
                    ? 'Se aplicará el trabajo de la campaña.'
                    : `Se aplicarán los ${number(items.length)} trabajos de la campaña.`}
                </p>
              )}
              <button type="button" className="text-button" onClick={() => setAdjustingWorks(true)}>
                Ajustar trabajos
              </button>
            </div>
          ) : (
            <section className="intervention-editor-work">
              <h3 ref={workHeading} tabIndex={registeringCampaign ? -1 : undefined}>
                <Wrench size={23} aria-hidden="true" />
                {items.length > 1 ? 'Trabajos' : 'Trabajo'}
              </h3>
              {items.map((item, index) => {
                const scope = options.data?.components.find(
                  (row) => row.component === item.component && row.system === item.system,
                );
                const products =
                  scope?.products ?? scope?.codes.map((code) => ({ code, description: '' })) ?? [];
                const unavailable = item.code && !scope?.codes.includes(item.code);
                return (
                  <article className="intervention-work-card" key={index}>
                    <div className="intervention-work-identity">
                      <InterventionPicker
                        label="Componente controlado"
                        required
                        value={item.component ? JSON.stringify([item.component, item.system]) : ''}
                        placeholder="Seleccionar componente…"
                        options={(options.data?.components ?? []).map((row) => ({
                          value: JSON.stringify([row.component, row.system]),
                          label: row.component,
                          detail: row.system || 'Sistema por definir',
                        }))}
                        onChange={(value) => {
                          const [component, system] = JSON.parse(value);
                          updateItem(index, { component, system, code: '' });
                        }}
                      />
                      <label>
                        <span>
                          Cantidad
                          <span className="intervention-required" aria-hidden="true" />
                        </span>
                        <input
                          type="number"
                          min="1"
                          max="1000000"
                          step="1"
                          required
                          value={item.quantity || ''}
                          onChange={(event) =>
                            updateItem(index, { quantity: Number(event.target.value) })
                          }
                        />
                      </label>
                    </div>
                    <InterventionLife
                      key={JSON.stringify([item.component, item.system, item.code])}
                      item={item}
                      padrones={vehicles.map((vehicle) => vehicle.padron).filter(Boolean)}
                      onChange={(change) => updateItem(index, change)}
                    />
                    <div className="intervention-optional">
                      <div className="intervention-optional-heading">
                        <span>Producto instalado y observación</span>
                        <small>Opcional</small>
                      </div>
                      <div className="intervention-optional-body">
                        {unavailable && (
                          <p className="notice error" role="alert">
                            El producto {item.code} ya no está activo o no pertenece a este
                            componente. Selecciona otro producto o déjalo sin identificar.
                          </p>
                        )}
                        <InterventionPicker
                          label="Producto instalado (opcional)"
                          value={item.code}
                          disabled={!item.component}
                          options={[
                            { value: '', label: 'Sin producto identificado' },
                            ...products.map((product) => ({
                              value: product.code,
                              label: product.description || 'Descripción no disponible',
                              detail: product.code,
                            })),
                          ]}
                          onChange={(code) => updateItem(index, { code })}
                          placeholder="Seleccionar por descripción…"
                        />
                        <label>
                          Observación del componente
                          <textarea
                            rows={2}
                            maxLength={1000}
                            value={item.notes}
                            onChange={(event) => updateItem(index, { notes: event.target.value })}
                          />
                        </label>
                      </div>
                    </div>
                    {items.length > 1 && (
                      <button
                        className="text-button"
                        type="button"
                        onClick={() => setItems((all) => all.filter((_, i) => i !== index))}
                      >
                        Quitar componente
                      </button>
                    )}
                  </article>
                );
              })}
              {(!campaign || editCampaign) && (
                <button
                  type="button"
                  className="text-button intervention-add"
                  onClick={() => setItems((all) => [...all, blankWork()])}
                >
                  <Plus size={17} />
                  Añadir componente
                </button>
              )}
              <div className="intervention-optional intervention-general-notes">
                <label>
                  <span className="intervention-optional-heading">
                    <span>
                      <FileText size={18} aria-hidden="true" />
                      Observación general
                    </span>
                  </span>
                  <textarea
                    rows={3}
                    maxLength={1000}
                    value={notes}
                    onChange={(event) => setNotes(event.target.value)}
                  />
                </label>
              </div>
            </section>
          )}
        </fieldset>
        <footer className="form-actions intervention-editor-footer">
          <button
            type="button"
            className="button secondary"
            onClick={close}
            disabled={save.isPending}
          >
            Cancelar
          </button>
          <button
            className="button primary"
            disabled={
              save.isPending ||
              !options.data ||
              Boolean(invalidProduct) ||
              (compact && vehicles.some((vehicle) => !vehicle.padron)) ||
              (save.error instanceof ApiError && save.error.uncertain)
            }
          >
            {save.isPending
              ? 'Guardando…'
              : editCampaign
                ? 'Guardar campaña'
                : registeringCampaign
                  ? vehicles.length === 1
                    ? 'Registrar padrón'
                    : 'Registrar padrones'
                  : 'Registrar trabajo'}
          </button>
        </footer>
      </form>
    </Modal>
  );
}

export function InterventionAnnul({ record, onClose }: { record: RecordRow; onClose: () => void }) {
  const client = useQueryClient();
  const [reason, setReason] = useState('');
  const releaseDraft = useDraft(Boolean(reason));
  const close = () =>
    requestNavigation(() => {
      releaseDraft();
      onClose();
    });
  const annul = useMutation({
    mutationFn: () =>
      appApi(root + '/' + record.id + '/anular', {
        method: 'POST',
        body: JSON.stringify({ expected_version: record.version, reason }),
      }),
    retry: false,
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ['interventions'] });
      await client.invalidateQueries({ queryKey: ['publication-state'] });
      releaseDraft();
      onClose();
    },
  });
  return (
    <Modal
      open
      title="Anular trabajo"
      description=""
      onClose={close}
      busy={annul.isPending}
      layer={3}
    >
      <form
        className="form"
        onSubmit={(event) => {
          event.preventDefault();
          annul.mutate();
        }}
      >
        <p>
          {record.component} · Padrón {record.padron} · {date(record.performed_on)}
        </p>
        {annul.error && <ErrorBox error={annul.error} />}
        <label>
          Motivo
          <textarea
            required
            minLength={3}
            maxLength={2000}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </label>
        <div className="form-actions">
          <button
            type="button"
            className="button secondary"
            onClick={close}
            disabled={annul.isPending}
          >
            Cancelar
          </button>
          <button
            className="button primary"
            disabled={annul.isPending || (annul.error instanceof ApiError && annul.error.uncertain)}
          >
            {annul.isPending ? 'Anulando…' : 'Anular y actualizar vencimiento'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
