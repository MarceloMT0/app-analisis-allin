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

type Progress = ComponentProgress | null | undefined;
type ChangeEvidence = ComponentProgress['evidence'];

function unavailableProgress(progress: Progress) {
  if (!progress) return 'Recorrido no disponible';
  if (progress.frequency_km == null) return 'Sin frecuencia definida';
  return progress.evidence ? 'Recorrido no calculable' : 'Sin cambio registrado';
}

function PartRemaining({ progress }: { progress: Progress }) {
  const remaining = progress?.remaining_km;
  const overdue = progress?.over_plan;
  return (
    <div className={`part-evidence-hero ${overdue ? 'overdue' : ''}`}>
      {remaining == null ? (
        <strong className="part-evidence-missing">{unavailableProgress(progress)}</strong>
      ) : (
        <>
          <span>{overdue ? 'Exceso de recorrido' : 'Km restantes'}</span>
          <strong>
            {kilometers(Math.abs(remaining))} <small>km</small>
          </strong>
        </>
      )}
    </div>
  );
}

function PartReferenceFrequency({ progress, label }: { progress: Progress; label?: string }) {
  if (progress?.frequency_km == null) return null;
  return (
    <div>
      <dt>{label || progress.frequency_source || 'Frecuencia de referencia'}</dt>
      <dd>
        {kilometers(progress.frequency_km)} <small>km</small>
      </dd>
    </div>
  );
}

function PartDistanceMetrics({
  progress,
  frequencyLabel,
}: {
  progress: Progress;
  frequencyLabel?: string;
}) {
  const distance = progress?.distance_km;
  return (
    <dl className="part-evidence-metrics">
      <div>
        <dt>Recorrido</dt>
        <dd>
          {distance == null ? (
            'Sin recorrido calculado'
          ) : (
            <>
              {kilometers(distance)} <small>km</small>
            </>
          )}
        </dd>
      </div>
      <PartReferenceFrequency progress={progress} label={frequencyLabel} />
    </dl>
  );
}

function ChangeFacts({ evidence }: { evidence: NonNullable<ChangeEvidence> }) {
  return (
    <dl className="part-evidence-facts">
      <div>
        <dt>Orden de trabajo</dt>
        <dd>{evidence.work_order || 'Sin OT'}</dd>
      </div>
      <div>
        <dt>Kilometraje al registro</dt>
        <dd>
          {evidence.odometer_km == null ? 'Sin lectura' : `${kilometers(evidence.odometer_km)} km`}
        </dd>
      </div>
      <div>
        <dt>Condición</dt>
        <dd>{evidence.condition || 'Sin identificar'}</dd>
      </div>
    </dl>
  );
}

function PartChangeRecord({
  evidence,
  codeDescriptions,
}: {
  evidence: ChangeEvidence | undefined;
  codeDescriptions: Record<string, string>;
}) {
  return (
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
          <ChangeFacts evidence={evidence} />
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
  );
}

function PartProgressNote({ reason }: { reason?: string }) {
  if (!reason || reason === 'Sin frecuencia definida') return null;
  return (
    <div className="notice">
      <p>{reason}</p>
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
  progress: Progress;
  statusLabel?: string;
  frequencyLabel?: string;
  codeDescriptions: Record<string, string>;
  children?: ReactNode;
  actions?: ReactNode;
  onClose: () => void;
}) {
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
        <PartRemaining progress={progress} />
        <PartDistanceMetrics progress={progress} frequencyLabel={frequencyLabel} />
        <PartChangeRecord evidence={progress?.evidence} codeDescriptions={codeDescriptions} />
        <PartProgressNote reason={progress?.reason} />

        {children}
        {actions && <footer className="part-evidence-footer">{actions}</footer>}
      </div>
    </Modal>
  );
}
