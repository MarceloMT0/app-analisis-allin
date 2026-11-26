import { useMemo, type Ref } from 'react';
import { BusFront, FileText, Layers, Plus, Wrench } from 'lucide-react';
import { InterventionPicker } from './InterventionPicker';
import { InterventionLife } from './InterventionLife';
import { InterventionVehicleFields } from './InterventionVehicleFields';
import {
  interventionProductAvailable,
  interventionProductOptions,
  interventionScopeKey,
  type IndexedOptions,
  type PickerOptions,
  type Work,
} from './InterventionModel';
import type { InterventionDraft } from './InterventionFormState';

type EditWork = (values: Partial<Work>) => void;

function CampaignIdentity({
  draft,
  options,
}: {
  draft: InterventionDraft;
  options: PickerOptions;
}) {
  const references = useMemo(
    () => [{ value: '', label: 'Sin padrón de referencia' }, ...options],
    [options],
  );
  return (
    <>
      <label>
        <span>
          Nombre de la campaña
          <span className="intervention-required" aria-hidden="true" />
        </span>
        <input
          required
          maxLength={200}
          value={draft.name}
          onChange={(event) => draft.setName(event.target.value)}
        />
      </label>
      <InterventionPicker
        label="Padrón de referencia (opcional)"
        value={draft.vehicles[0].padron}
        placeholder="Seleccionar padrón…"
        options={references}
        onChange={(padron) => draft.updateVehicle(0, { padron })}
      />
    </>
  );
}

function InterventionBusList({
  draft,
  options,
}: {
  draft: InterventionDraft;
  options: PickerOptions;
}) {
  const removable = draft.vehicles.length > 1;
  return (
    <>
      {draft.vehicles.map((vehicle, index) => (
        <InterventionVehicleFields
          key={index}
          vehicle={vehicle}
          options={options}
          onChange={(values) => draft.updateVehicle(index, values)}
          onRemove={removable ? () => draft.removeVehicle(index) : undefined}
        />
      ))}
      <button type="button" className="text-button intervention-add" onClick={draft.addVehicle}>
        <Plus size={17} /> Añadir bus
      </button>
    </>
  );
}

export function InterventionVehiclePanel({
  draft,
  options,
  editCampaign,
  compact,
}: {
  draft: InterventionDraft;
  options: PickerOptions;
  editCampaign: boolean;
  compact: boolean;
}) {
  return (
    <aside className="intervention-editor-buses">
      {!compact && (
        <h3>
          {editCampaign ? (
            <Layers size={22} aria-hidden="true" />
          ) : (
            <BusFront size={23} aria-hidden="true" />
          )}
          {editCampaign ? 'Campaña' : draft.vehicles.length > 1 ? 'Buses' : 'Bus'}
        </h3>
      )}
      {editCampaign ? (
        <CampaignIdentity draft={draft} options={options} />
      ) : (
        <InterventionBusList draft={draft} options={options} />
      )}
    </aside>
  );
}

function InterventionWorkIdentity({
  item,
  options,
  onChange,
}: {
  item: Work;
  options: PickerOptions;
  onChange: EditWork;
}) {
  return (
    <div className="intervention-work-identity">
      <InterventionPicker
        label="Componente controlado"
        required
        value={item.component ? interventionScopeKey(item) : ''}
        placeholder="Seleccionar componente…"
        options={options}
        onChange={(value) => {
          const [component, system] = JSON.parse(value);
          onChange({ component, system, code: '' });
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
          onChange={(event) => onChange({ quantity: Number(event.target.value) })}
        />
      </label>
    </div>
  );
}

function InterventionWorkProduct({
  item,
  index,
  onChange,
}: {
  item: Work;
  index: IndexedOptions;
  onChange: EditWork;
}) {
  const scope = index.scopes.get(interventionScopeKey(item));
  const products = useMemo(() => interventionProductOptions(scope), [scope]);
  return (
    <div className="intervention-optional">
      <div className="intervention-optional-heading">
        <span>Producto instalado y observación</span>
        <small>Opcional</small>
      </div>
      <div className="intervention-optional-body">
        {!interventionProductAvailable(item, index) && (
          <p className="notice error" role="alert">
            El producto {item.code} ya no está activo o no pertenece a este componente. Selecciona
            otro producto o déjalo sin identificar.
          </p>
        )}
        <InterventionPicker
          label="Producto instalado (opcional)"
          value={item.code}
          disabled={!item.component}
          options={products}
          onChange={(code) => onChange({ code })}
          placeholder="Seleccionar por descripción…"
        />
        <label>
          Observación del componente
          <textarea
            rows={2}
            maxLength={1000}
            value={item.notes}
            onChange={(event) => onChange({ notes: event.target.value })}
          />
        </label>
      </div>
    </div>
  );
}

function InterventionWorkCard({
  item,
  selected,
  index,
  onChange,
  remove,
}: {
  item: Work;
  selected: string[];
  index: IndexedOptions;
  onChange: EditWork;
  remove?: () => void;
}) {
  return (
    <article className="intervention-work-card">
      <InterventionWorkIdentity item={item} options={index.componentOptions} onChange={onChange} />
      <InterventionLife
        key={JSON.stringify([item.component, item.system, item.code])}
        item={item}
        selected={selected}
        onChange={onChange}
      />
      <InterventionWorkProduct item={item} index={index} onChange={onChange} />
      {remove && (
        <button className="text-button" type="button" onClick={remove}>
          Quitar componente
        </button>
      )}
    </article>
  );
}

function InterventionGeneralNotes({
  notes,
  onChange,
}: {
  notes: string;
  onChange: (value: string) => void;
}) {
  return (
    <div className="intervention-optional intervention-general-notes">
      <label>
        <span className="intervention-optional-heading">
          <span>
            <FileText size={18} aria-hidden="true" /> Observación general
          </span>
        </span>
        <textarea
          rows={3}
          maxLength={1000}
          value={notes}
          onChange={(event) => onChange(event.target.value)}
        />
      </label>
    </div>
  );
}

export function InterventionWorkPanel({
  draft,
  index,
  heading,
  registeringCampaign,
  canAdd,
}: {
  draft: InterventionDraft;
  index: IndexedOptions;
  heading: Ref<HTMLHeadingElement>;
  registeringCampaign: boolean;
  canAdd: boolean;
}) {
  const multiple = draft.items.length > 1;
  return (
    <section className="intervention-editor-work">
      <h3 ref={heading} tabIndex={registeringCampaign ? -1 : undefined}>
        <Wrench size={23} aria-hidden="true" /> {multiple ? 'Trabajos' : 'Trabajo'}
      </h3>
      {draft.items.map((item, offset) => (
        <InterventionWorkCard
          key={offset}
          item={item}
          selected={draft.padrones}
          index={index}
          onChange={(values) => draft.updateItem(offset, values)}
          remove={multiple ? () => draft.removeItem(offset) : undefined}
        />
      ))}
      {canAdd && (
        <button type="button" className="text-button intervention-add" onClick={draft.addItem}>
          <Plus size={17} /> Añadir componente
        </button>
      )}
      <InterventionGeneralNotes notes={draft.notes} onChange={draft.setNotes} />
    </section>
  );
}
