import { useState } from 'react';
import { useViewState } from './navigation';
import { MessageSquare } from 'lucide-react';
import { AlertActionForm } from './Operations';
import { type Alert, alertLabels, date } from './api';
import { Badge, Empty } from './ui';

export function AlertList({
  alerts,
  onSaved,
}: {
  alerts: Alert[];
  onSaved: (message: string) => void;
}) {
  const [attention] = useViewState<string[]>('attention_status', []);
  const [selected, setSelected] = useState<Alert | null>(null);
  const visible = attention.length
    ? alerts.filter((alert) => attention.includes(alert.current_status))
    : alerts;
  return (
    <>
      {visible.length === 0 ? (
        <Empty title="Sin alertas en esta selección">
          No hay alertas calculadas que coincidan con el estado seleccionado.
        </Empty>
      ) : (
        <div className="alert-list">
          {visible.map((alert) => (
            <article className="alert-card" key={alert.id}>
              <div className={`severity severity-${alert.severity}`} aria-hidden="true" />
              <div className="alert-content">
                <div className="alert-heading">
                  <strong>{alert.title}</strong>
                  <Badge>{alertLabels[alert.current_status]}</Badge>
                </div>
                <p>{alert.detail}</p>
                <div className="alert-meta">
                  <span>Padrón {alert.padron}</span>
                  <span>
                    {alert.last_action_at
                      ? `Última atención: ${date(alert.last_action_at, true)}`
                      : 'Sin atención registrada'}
                  </span>
                </div>
              </div>
              <button
                className="button secondary"
                onClick={() => setSelected(alert)}
                aria-label={`Gestionar alerta ${alert.title} del padrón ${alert.padron}`}
              >
                <MessageSquare size={16} />
                Gestionar
              </button>
            </article>
          ))}
        </div>
      )}
      {selected && (
        <AlertActionForm alert={selected} onClose={() => setSelected(null)} onSaved={onSaved} />
      )}
    </>
  );
}
