import { useState } from 'react';
import { Search, Plus, ClipboardList, Layers } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { appApi, date, number } from './api';
import { ErrorBox, Modal } from './ui';
import { usePublicationState } from './publicationState';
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
type Campaign = { id: string; name: string; notes: string; items: Work[]; version: number };
type RecordRow = Work & {
  id: string;
  campaign_name: string;
  padron: string;
  performed_on: string;
  odometer_km: number;
  is_active: boolean;
  version: number;
};
type Vehicle = { padron: string; performed_on: string; odometer_km: string | null };
type OdometerReference = { odometer_km: number | null; reading_date: string | null };
const odometerKey = (vehicle: Vehicle) => [
  'intervention-odometer',
  vehicle.padron,
  vehicle.performed_on,
];
type Scope = { component: string; system: string; codes: string[] };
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
  return (
    <div className="form-grid">
      <label>
        Padrón
        <select
          required
          value={vehicle.padron}
          onChange={(e) => onChange({ padron: e.target.value, odometer_km: null })}
        >
          <option value="">Seleccionar</option>
          {options.map((r) => (
            <option value={r.padron} key={r.padron}>
              {r.padron} · {r.family}
            </option>
          ))}
        </select>
      </label>
      <label>
        Fecha
        <input
          type="date"
          required
          max={today()}
          value={vehicle.performed_on}
          onChange={(e) => onChange({ performed_on: e.target.value, odometer_km: null })}
        />
      </label>
      <div className="intervention-life">
        <label>
          Kilometraje al intervenir
          <input
            type="number"
            min="0"
            max="100000000"
            step="any"
            required
            value={vehicle.odometer_km ?? reading.data?.odometer_km ?? ''}
            onChange={(e) => onChange({ odometer_km: e.target.value })}
          />
        </label>
        <small className="muted" role="status">
          {manual
            ? 'Kilometraje personalizado'
            : reading.isFetching
              ? 'Buscando kilometraje…'
              : reading.data?.reading_date
                ? 'Lectura del ' + date(reading.data.reading_date)
                : vehicle.padron && !reading.error
                  ? 'Sin lectura para esta fecha. Indica el kilometraje.'
                  : ''}
        </small>
        {manual && (
          <button
            type="button"
            className="text-button"
            onClick={() => onChange({ odometer_km: null })}
          >
            Usar km importados
          </button>
        )}
        {reading.error && !manual && (
          <ErrorBox error={reading.error} retry={() => void reading.refetch()} />
        )}
      </div>
      {onRemove && (
        <button className="text-button" type="button" onClick={onRemove}>
          Quitar padrón
        </button>
      )}
    </div>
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
  return (
    <>
      <label>
        Trabajo
        <select
          value={item.condition}
          onChange={(e) => onChange({ condition: e.target.value as Work['condition'] })}
        >
          <option value="repair">
            Reparación
            {uniform('repair_km') != null ? ' · ' + number(uniform('repair_km')) + ' km' : ''}
          </option>
          <option value="new">
            Reemplazo nuevo
            {uniform('new_km') != null ? ' · ' + number(uniform('new_km')) + ' km' : ''}
          </option>
        </select>
      </label>
      <div className="intervention-life">
        {custom ? (
          <label>
            Vida personalizada (km)
            <input
              type="number"
              min="1"
              max="10000000"
              step="any"
              required
              value={item.life_km ?? ''}
              onChange={(e) =>
                onChange({ life_km: e.target.value ? Number(e.target.value) : null })
              }
            />
          </label>
        ) : (
          <div>
            <span className="filter-label">Vida que se asignará</span>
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
                        ? number(automatic) + ' km'
                        : missingFrequency
                          ? 'Sin frecuencia configurada'
                          : rows.length
                            ? 'Según cada padrón'
                            : 'Sin datos de frecuencia'}
            </strong>
            {missingFrequency && (
              <p className="muted">Define la frecuencia en Componentes o personaliza los km.</p>
            )}
            {!preview.isFetching && !missingFrequency && automatic == null && rows.length > 0 && (
              <ul>
                {rows.map((r) => (
                  <li key={r.padron}>
                    Padrón {r.padron}:{' '}
                    {r[key] == null ? 'Indicar km personalizados' : number(r[key]) + ' km'}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
        {preview.error && !custom && (
          <ErrorBox error={preview.error} retry={() => void preview.refetch()} />
        )}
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
    </>
  );
}

export function InterventionForm({
  initial = {},
  campaign,
  editCampaign = false,
  onClose,
}: {
  initial?: Initial;
  campaign?: Campaign;
  editCampaign?: boolean;
  onClose: () => void;
}) {
  const client = useQueryClient();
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
  const options = useQuery({
    queryKey: ['intervention-options'],
    queryFn: ({ signal }) =>
      appApi<{ components: Scope[]; vehicles: { padron: string; family: string }[] }>(
        root + '/opciones',
        { signal },
      ),
  });
  const save = useMutation({
    mutationFn: () =>
      appApi(editCampaign ? root + '/campanas' + (campaign ? '/' + campaign.id : '') : root, {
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
      }),
    retry: false,
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ['interventions'] });
      await client.invalidateQueries({ queryKey: ['publication-state'] });
      onClose();
    },
  });
  const updateItem = (i: number, values: Partial<Work>) =>
    setItems((all) => all.map((r, j) => (i === j ? { ...r, ...values } : r)));
  return (
    <Modal
      open
      description=""
      wide
      layer={2}
      title={
        editCampaign
          ? campaign
            ? 'Editar campaña'
            : 'Nueva campaña'
          : campaign
            ? 'Registrar campaña · ' + campaign.name
            : 'Registrar intervención'
      }
      onClose={onClose}
      busy={save.isPending}
    >
      <form
        className="form intervention-form"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        {options.error && <ErrorBox error={options.error} />}
        {save.error && <ErrorBox error={save.error} />}
        <fieldset disabled={save.isPending || !options.data} className="form-grid">
          {editCampaign && (
            <label>
              Nombre de la campaña
              <input
                required
                maxLength={200}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </label>
          )}
          {!editCampaign && (
            <section className="cw-section">
              <h3>Padrones intervenidos</h3>
              {vehicles.map((v, i) => (
                <InterventionVehicleFields
                  key={i}
                  vehicle={v}
                  options={options.data?.vehicles ?? []}
                  onChange={(values) =>
                    setVehicles((all) => all.map((r, j) => (i === j ? { ...r, ...values } : r)))
                  }
                  onRemove={
                    vehicles.length > 1
                      ? () => setVehicles((all) => all.filter((_, j) => j !== i))
                      : undefined
                  }
                />
              ))}
              <button
                type="button"
                className="button secondary"
                onClick={() =>
                  setVehicles((all) => [
                    ...all,
                    { padron: '', performed_on: today(), odometer_km: null },
                  ])
                }
              >
                + Padrón
              </button>
            </section>
          )}
          {editCampaign && (
            <label>
              Padrón de referencia (opcional)
              <select
                value={vehicles[0].padron}
                onChange={(e) => setVehicles((all) => [{ ...all[0], padron: e.target.value }])}
              >
                <option value="">Seleccionar para ver los km automáticos</option>
                {options.data?.vehicles.map((v) => (
                  <option value={v.padron} key={v.padron}>
                    {v.padron} · {v.family}
                  </option>
                ))}
              </select>
            </label>
          )}
          <section className="cw-section">
            <h3>Trabajos realizados</h3>
            {items.map((item, i) => {
              const scope = options.data?.components.find(
                (r) => r.component === item.component && r.system === item.system,
              );
              return (
                <article className="cw-frequency-variant" key={i}>
                  <div className="form-grid">
                    <label>
                      Componente
                      <select
                        required
                        value={JSON.stringify([item.component, item.system])}
                        onChange={(e) => {
                          const [component, system] = JSON.parse(e.target.value);
                          updateItem(i, { component, system, code: '' });
                        }}
                      >
                        <option value={JSON.stringify(['', ''])}>Seleccionar</option>
                        {options.data?.components.map((r) => (
                          <option
                            value={JSON.stringify([r.component, r.system])}
                            key={JSON.stringify(r)}
                          >
                            {r.component} · {r.system || 'Sistema por definir'}
                          </option>
                        ))}
                      </select>
                    </label>
                    <InterventionLife
                      key={JSON.stringify([item.component, item.system, item.code])}
                      item={item}
                      padrones={vehicles.map((v) => v.padron).filter(Boolean)}
                      onChange={(change) => updateItem(i, change)}
                    />
                    <label>
                      Cantidad
                      <input
                        type="number"
                        min="1"
                        max="1000000"
                        step="1"
                        required
                        value={item.quantity || ''}
                        onChange={(e) => updateItem(i, { quantity: Number(e.target.value) })}
                      />
                    </label>
                    <label>
                      Código instalado (opcional)
                      <select
                        value={item.code}
                        onChange={(e) => updateItem(i, { code: e.target.value })}
                      >
                        <option value="">Sin código identificado</option>
                        {scope?.codes.map((code) => (
                          <option key={code}>{code}</option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Observación del componente
                      <input
                        maxLength={1000}
                        value={item.notes}
                        onChange={(e) => updateItem(i, { notes: e.target.value })}
                      />
                    </label>
                  </div>
                  {items.length > 1 && (
                    <button
                      className="text-button"
                      type="button"
                      onClick={() => setItems((all) => all.filter((_, j) => j !== i))}
                    >
                      Quitar componente
                    </button>
                  )}
                </article>
              );
            })}
            {(!campaign || editCampaign) && (
              <button
                className="button secondary"
                type="button"
                onClick={() => setItems((all) => [...all, blankWork()])}
              >
                + Componente
              </button>
            )}
          </section>
          <label>
            Observación general
            <textarea maxLength={1000} value={notes} onChange={(e) => setNotes(e.target.value)} />
          </label>
        </fieldset>
        {!editCampaign && (
          <p className="muted">
            La vida se cuenta desde el kilometraje de la intervención. Sin salida ERP. Los valores
            vacíos usan 100 % para nuevo y 50 % para reparación, por padrón.
          </p>
        )}
        <div className="form-actions">
          <button
            type="button"
            className="button secondary"
            onClick={onClose}
            disabled={save.isPending}
          >
            Cancelar
          </button>
          <button className="button primary" disabled={save.isPending || !options.data}>
            {save.isPending
              ? 'Guardando…'
              : editCampaign
                ? 'Guardar campaña'
                : 'Registrar y actualizar vencimientos'}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export default function Interventions() {
  const publication = usePublicationState();
  const client = useQueryClient();
  const [modal, setModal] = useState<{ edit: boolean; campaign?: Campaign } | null>(null);
  const [offset, setOffset] = useState(0);
  const [padron, setPadron] = useState('');
  const [cancel, setCancel] = useState<RecordRow | null>(null);
  const [reason, setReason] = useState('');
  const campaigns = useQuery({
    queryKey: ['interventions', 'campaigns'],
    queryFn: ({ signal }) => appApi<Campaign[]>(root + '/campanas', { signal }),
  });
  const history = useQuery({
    queryKey: ['interventions', 'history', padron, offset],
    queryFn: ({ signal }) =>
      appApi<{ items: RecordRow[]; has_more: boolean }>(
        root + `?offset=${offset}&padron=${encodeURIComponent(padron)}`,
        { signal },
      ),
  });
  const annul = useMutation({
    mutationFn: () =>
      appApi(root + '/' + cancel!.id + '/anular', {
        method: 'POST',
        body: JSON.stringify({ expected_version: cancel!.version, reason }),
      }),
    retry: false,
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ['interventions'] });
      setCancel(null);
    },
  });
  return (
    <section className="interventions-workspace" aria-label="Gestión de intervenciones y campañas">
      {publication.data?.active && (
        <p role="status" className="muted">
          Actualizando vencimientos… Se conserva la última publicación.
        </p>
      )}

      <section className="interventions-panel" aria-labelledby="campaigns-heading">
        <header className="interventions-section-heading">
          <h2 id="campaigns-heading">
            <Layers size={19} aria-hidden="true" />
            Campañas
          </h2>
          <button className="button secondary" onClick={() => setModal({ edit: true })}>
            <Plus size={16} aria-hidden="true" />
            Nueva campaña
          </button>
        </header>
        {campaigns.error && <ErrorBox error={campaigns.error} />}
        {campaigns.isPending ? (
          <p>Cargando campañas…</p>
        ) : !campaigns.data?.length ? (
          <div className="interventions-empty">
            <p>Sin campañas creadas</p>
          </div>
        ) : (
          campaigns.data.map((c) => (
            <article className="interventions-campaign" key={c.id}>
              <div className="interventions-campaign-content">
                <h3>{c.name}</h3>
                <p>
                  {c.items
                    .map(
                      (r) =>
                        `${r.component} × ${r.quantity ?? 1} · ${r.condition === 'new' ? 'Nuevo' : 'Reparar'}`,
                    )
                    .join(' / ')}
                </p>
              </div>
              <div className="interventions-campaign-actions">
                <button
                  className="button primary"
                  onClick={() => setModal({ edit: false, campaign: c })}
                >
                  Añadir padrones
                </button>
                <button
                  className="text-button"
                  onClick={() => setModal({ edit: true, campaign: c })}
                >
                  Editar campaña
                </button>
              </div>
            </article>
          ))
        )}
      </section>
      <section className="interventions-panel" aria-labelledby="interventions-heading">
        <header className="interventions-section-heading">
          <h2 id="interventions-heading">
            <ClipboardList size={19} aria-hidden="true" />
            Intervenciones registradas
          </h2>
          <button className="button primary" onClick={() => setModal({ edit: false })}>
            <Plus size={16} aria-hidden="true" />
            Registrar intervención
          </button>
        </header>

        <label className="interventions-search">
          Buscar padrón
          <span>
            <Search size={17} aria-hidden="true" />
            <input
              placeholder="Número de padrón"
              inputMode="numeric"
              value={padron}
              onChange={(e) => {
                setPadron(e.target.value);
                setOffset(0);
              }}
            />
          </span>
        </label>
        {history.error && <ErrorBox error={history.error} />}
        {history.isPending ? (
          <p>Cargando intervenciones…</p>
        ) : !history.data?.items.length ? (
          <div className="interventions-empty">
            <p>
              {padron ? 'Sin intervenciones para este padrón' : 'Sin intervenciones registradas'}
            </p>
          </div>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Padrón / componente</th>
                  <th>Fecha / km</th>
                  <th>Trabajo / vida</th>
                  <th>Observación</th>
                  <th>Estado</th>
                </tr>
              </thead>
              <tbody>
                {history.data.items.map((r) => (
                  <tr key={r.id}>
                    <td>
                      {r.padron} · {r.component}
                      <small>Cantidad: {number(r.quantity ?? 1)}</small>
                      <small>{r.campaign_name}</small>
                    </td>
                    <td>
                      {date(r.performed_on)}
                      <br />
                      {number(r.odometer_km)} km
                    </td>
                    <td>
                      {r.condition === 'new' ? 'Nuevo externo' : 'Reparación'}
                      <br />
                      {number(r.life_km)} km
                    </td>
                    <td>{r.notes || '—'}</td>
                    <td>
                      {r.is_active ? (
                        <button
                          className="text-button"
                          onClick={() => {
                            setCancel(r);
                            setReason('');
                            annul.reset();
                          }}
                        >
                          Anular
                        </button>
                      ) : (
                        'Anulada'
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {(offset > 0 || history.data?.has_more) && (
          <nav className="interventions-pagination" aria-label="Páginas de intervenciones">
            <button
              className="button secondary"
              disabled={!offset}
              onClick={() => setOffset(Math.max(0, offset - 25))}
            >
              Anterior
            </button>
            <button
              className="button secondary"
              disabled={!history.data?.has_more}
              onClick={() => setOffset(offset + 25)}
            >
              Siguiente
            </button>
          </nav>
        )}
      </section>
      {modal && (
        <InterventionForm
          campaign={modal.campaign}
          editCampaign={modal.edit}
          onClose={() => setModal(null)}
        />
      )}
      {cancel && (
        <Modal
          open
          title="Anular intervención"
          description=""
          onClose={() => setCancel(null)}
          busy={annul.isPending}
        >
          <form
            className="form"
            onSubmit={(e) => {
              e.preventDefault();
              annul.mutate();
            }}
          >
            {annul.error && <ErrorBox error={annul.error} />}
            <label>
              Motivo
              <textarea
                required
                minLength={3}
                maxLength={2000}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
            </label>
            <button className="button primary" disabled={annul.isPending}>
              Anular y actualizar vencimiento
            </button>
          </form>
        </Modal>
      )}
    </section>
  );
}
