import { Check, ClipboardList, Package, Wrench } from 'lucide-react';
import type { MaintenancePlan } from './api';
import type { ExecutionObservations } from './MaintenanceExecutionState';

type Item = MaintenancePlan['items'][number];
type ExecutionEditor = {
  observations: ExecutionObservations;
  onObservation: (row: number, observation: string | null) => void;
};

function executionMetadata(item: Item, isPart: boolean) {
  const references = [item.code, item.component].filter(Boolean).join(' · ');
  if (!isPart) return references;
  const values = [references || 'Código o componente controlado pendiente'];
  if (item.quantity != null) values.push(`${item.quantity} ${item.unit || ''}`.trim());
  return values.join(' · ');
}

function ExecutionItemLabels({ item, isPart }: { item: Item; isPart: boolean }) {
  const meta = executionMetadata(item, isPart);
  return (
    <div className="execution-item">
      <span className="execution-icon">
        {isPart ? <Package size={17} /> : <Wrench size={17} />}
      </span>
      <div>
        {!isPart && <strong>{item.activity || 'Trabajo del plan'}</strong>}
        {meta && <small>{meta}</small>}
      </div>
    </div>
  );
}

function ExecutionRow({
  item,
  isPart,
  observations,
  onObservation,
}: ExecutionEditor & {
  item: Item;
  isPart: boolean;
}) {
  const note = observations[item.source_row];
  const completed = note === undefined;
  return (
    <div className={`execution-row ${completed ? '' : 'not-completed'}`}>
      <ExecutionItemLabels item={item} isPart={isPart} />
      <label className="execution-toggle">
        <input
          type="checkbox"
          aria-label="Realizado"
          checked={completed}
          onChange={(event) => onObservation(item.source_row, event.target.checked ? null : '')}
        />
        <span>
          <Check size={15} /> Realizado
        </span>
      </label>
      {!completed && (
        <label className="execution-observation">
          ¿Por qué no se realizó?
          <textarea
            required
            autoFocus
            rows={2}
            maxLength={2000}
            value={note}
            placeholder="Ej. No llegó el repuesto"
            onChange={(event) => onObservation(item.source_row, event.target.value)}
          />
        </label>
      )}
    </div>
  );
}

function ExecutionSections({ plan, ...editing }: { plan: MaintenancePlan } & ExecutionEditor) {
  if (!plan.items.length) return <div className="execution-empty">{plan.message}</div>;
  return (
    <div className="execution-list execution-sections">
      {plan.independent_tasks.length > 0 && (
        <section className="execution-section" aria-labelledby="independent-work-title">
          <h4 id="independent-work-title">
            <Wrench size={16} /> Trabajos independientes
            <span>{plan.independent_tasks.length}</span>
          </h4>
          {plan.independent_tasks.map((item) => (
            <ExecutionRow key={item.source_row} item={item} isPart={false} {...editing} />
          ))}
        </section>
      )}
      {plan.part_groups.length > 0 && (
        <section className="execution-section" aria-labelledby="parts-title">
          <h4 id="parts-title">
            <Package size={16} /> Repuestos
            <span>{plan.part_groups.reduce((total, group) => total + group.items.length, 0)}</span>
          </h4>
          {plan.part_groups.map((group) => (
            <div
              className="execution-activity"
              key={`${group.activity}:${group.items.map((item) => item.source_row).join('-')}`}
            >
              <div className="execution-activity-title">
                <span>Actividad</span>
                <strong>{group.activity}</strong>
              </div>
              {group.items.map((item) => (
                <ExecutionRow key={item.source_row} item={item} isPart {...editing} />
              ))}
            </div>
          ))}
        </section>
      )}
    </div>
  );
}

export function MaintenanceExecutionChecklist({
  plan,
  disabled,
  onCompleteAll,
  ...editing
}: { plan: MaintenancePlan; disabled: boolean; onCompleteAll: () => void } & ExecutionEditor) {
  const incomplete = Object.keys(editing.observations).length;
  return (
    <fieldset disabled={disabled} className="execution-checklist">
      <div className="execution-heading">
        <div>
          <ClipboardList size={20} />
          <div>
            <h3>Ejecución del {plan.maintenance_type}</h3>
            <p>
              Familia {plan.family || 'sin familia'} · {plan.items.length} elementos
            </p>
          </div>
        </div>
        {incomplete > 0 && (
          <button type="button" className="text-button" onClick={onCompleteAll}>
            Marcar todo realizado
          </button>
        )}
      </div>
      <ExecutionSections plan={plan} {...editing} />
      <div className="execution-summary" role="status">
        {incomplete === 0
          ? 'Todos aparecen realizados. Desmarca únicamente lo que no se hizo.'
          : `${incomplete} ${incomplete === 1 ? 'elemento no realizado' : 'elementos no realizados'}`}
      </div>
    </fieldset>
  );
}
