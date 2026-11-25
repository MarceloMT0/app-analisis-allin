import { date, mpLabels, type Maintenance, type MPStatus } from './api';
import { kilometers } from './distanceFormat';
import { Badge, Empty } from './ui';

function MaintenanceExecutionHistory({ items = [] }: { items: Maintenance['execution_items'] }) {
  if (!items.length) return null;
  const incomplete = items.filter((item) => !item.completed);
  return (
    <details>
      <summary>
        {items.length - incomplete.length} de {items.length} elementos realizados
      </summary>
      <div className="execution-history">
        {incomplete.length ? (
          incomplete.map((item) => (
            <p key={item.id}>
              <strong>{item.description || item.activity || item.code}</strong> {item.observation}
            </p>
          ))
        ) : (
          <p>Todos los repuestos y trabajos quedaron registrados como realizados.</p>
        )}
      </div>
    </details>
  );
}

type HistoryActions = { onTransition: (item: Maintenance, target: MPStatus) => void };

function MaintenanceHistoryRow({ item, onTransition }: { item: Maintenance } & HistoryActions) {
  return (
    <tr>
      <td>
        <strong>{item.maintenance_type}</strong>
        <small>{date(item.performed_on)}</small>
        {item.notes && (
          <details>
            <summary>Observación</summary>
            <p className="history-note">{item.notes}</p>
          </details>
        )}
        <MaintenanceExecutionHistory items={item.execution_items} />
      </td>
      <td>{item.work_order || '—'}</td>
      <td className="numeric">{kilometers(item.odometer_km)}</td>
      <td>
        <small>{item.source === 'app' ? 'Allin' : 'Excel · solo lectura'}</small>
        <Badge>{mpLabels[item.status]}</Badge>
      </td>
      <td>
        <div className="row-actions">
          {item.allowed_statuses.map((target) => (
            <button
              key={target}
              className={`text-button ${target === 'voided' ? 'text-danger' : ''}`}
              onClick={() => onTransition(item, target)}
            >
              {target === 'confirmed' ? 'Confirmar' : 'Anular'}
            </button>
          ))}
        </div>
      </td>
    </tr>
  );
}

export function MaintenanceHistory({
  items,
  onTransition,
}: { items: Maintenance[] } & HistoryActions) {
  if (!items.length) return <Empty title="Sin mantenimientos registrados" />;
  return (
    <div className="table-scroll">
      <table className="history-table">
        <thead>
          <tr>
            <th>Fecha / MP</th>
            <th>Orden de trabajo</th>
            <th>Kilometraje</th>
            <th>Origen / estado</th>
            <th>Acciones</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <MaintenanceHistoryRow key={item.id} item={item} onTransition={onTransition} />
          ))}
        </tbody>
      </table>
    </div>
  );
}
