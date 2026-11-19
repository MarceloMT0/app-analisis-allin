import { kilometers } from './distanceFormat';
import type { ReactNode } from 'react';
import { date, type ComponentProgress } from './api';
import { Badge, Modal } from './ui';
import './styles/part-evidence.css';

export function RecordedProducts({
  codes,
  descriptions,
}: {
  codes: string[];
  descriptions: Record<string, string>;
}) {
  return (
    <div className="part-record-products">
      {codes.length ? (
        [...new Set(codes)].map((code) => (
          <div key={code}>
            <strong>{descriptions[code] || 'Descripción no disponible'}</strong>
            <small>Código ERP · {code}</small>
          </div>
        ))
      ) : (
        <p className="muted">Sin producto identificado en el registro</p>
      )}
    </div>
  );
}

// Shared presentation; each caller supplies its own published progress and evidence.
export function PartEvidenceView({
  title,
  description,
  progress,
  statusLabel,
  frequencyLabel,
  codeDescriptions,
  children,
  actions,
  onClose,
}: {
  title: string;
  description: string;
  progress: ComponentProgress | null | undefined;
  statusLabel?: string;
  frequencyLabel?: string;
  codeDescriptions: Record<string, string>;
  children?: ReactNode;
  actions?: ReactNode;
  onClose: () => void;
}) {
  const evidence = progress?.evidence;
  return (
    <Modal
      open
      title={title}
      description={description}
      onClose={onClose}
      layer={1}
      className="part-evidence-dialog"
      closeOnOutside
    >
      <div className="part-evidence">
        {statusLabel && <Badge>{statusLabel}</Badge>}
        <div className={`part-evidence-hero ${progress?.over_plan ? 'overdue' : ''}`}>
          {progress?.remaining_km != null ? (
            <>
              <span>{progress?.over_plan ? 'Exceso de recorrido' : 'Km restantes'}</span>
              <strong>
                {kilometers(Math.abs(progress.remaining_km))} <small>km</small>
              </strong>
            </>
          ) : (
            <strong className="part-evidence-missing">
              {!progress
                ? 'Recorrido no disponible'
                : progress.frequency_km == null
                  ? 'Sin frecuencia definida'
                  : !evidence
                    ? 'Sin cambio registrado'
                    : 'Recorrido no calculable'}
            </strong>
          )}
        </div>
        <dl className="part-evidence-metrics">
          <div>
            <dt>Recorrido</dt>
            <dd>
              {progress?.distance_km == null ? (
                'Sin recorrido calculado'
              ) : (
                <>
                  {kilometers(progress.distance_km)} <small>km</small>
                </>
              )}
            </dd>
          </div>
          {progress?.frequency_km != null && (
            <div>
              <dt>{frequencyLabel || progress?.frequency_source || 'Frecuencia de referencia'}</dt>
              <dd>
                {kilometers(progress.frequency_km)} <small>km</small>
              </dd>
            </div>
          )}
        </dl>
        <section className="part-evidence-record" aria-label="Último registro">
          <h3>
            {evidence?.kind === 'manual_intervention'
              ? 'Intervención registrada'
              : 'Último cambio registrado'}
          </h3>
          {evidence ? (
            <>
              <p className="part-evidence-date">{date(evidence.date)}</p>
              <span className="part-evidence-label">Producto registrado</span>
              <RecordedProducts codes={evidence.codes} descriptions={codeDescriptions} />
              <dl className="part-evidence-facts">
                <div>
                  <dt>Orden de trabajo</dt>
                  <dd>{evidence.work_order || 'Sin OT'}</dd>
                </div>
                <div>
                  <dt>Kilometraje al registro</dt>
                  <dd>
                    {evidence.odometer_km == null
                      ? 'Sin lectura'
                      : `${kilometers(evidence.odometer_km)} km`}
                  </dd>
                </div>
                <div>
                  <dt>Condición</dt>
                  <dd>{evidence.condition || 'Sin identificar'}</dd>
                </div>
              </dl>
              {evidence.observation && (
                <p className="part-evidence-observation">
                  <strong>Observación:</strong> {evidence.observation}
                </p>
              )}
            </>
          ) : (
            <p className="muted">No hay evidencia de un cambio en esta publicación.</p>
          )}
        </section>
        {progress?.reason && progress.reason !== 'Sin frecuencia definida' && (
          <div className="notice">
            <p>{progress?.reason}</p>
          </div>
        )}
        {children}
        {actions && <footer className="part-evidence-footer">{actions}</footer>}
      </div>
    </Modal>
  );
}
