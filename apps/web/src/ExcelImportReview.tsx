import { FileSpreadsheet, RefreshCw } from 'lucide-react';
import { date } from './api';
import {
  completedImport,
  processingImport,
  statusLabels,
  type ImportJob,
} from './ExcelImportContract';
import type { ExcelImportAction } from './ExcelImportOperations';
import { ImportReport } from './ExcelImportReport';

type ReviewProps = {
  job: ImportJob;
  writable: boolean;
  writeLocked: boolean;
  acknowledged: boolean;
  setAcknowledged: (checked: boolean) => void;
  action: (name: ExcelImportAction, acknowledged: boolean) => Promise<void>;
};

function ImportReviewStatus({ job }: { job: ImportJob }) {
  const completed = completedImport(job.status);
  const processing = processingImport(job.status);
  return (
    <>
      <div
        className={`import-status-heading ${job.status === 'failed' ? 'is-error' : completed ? 'is-success' : ''}`}
        role="status"
      >
        {processing ? (
          <RefreshCw size={22} className="spin" aria-hidden="true" />
        ) : (
          <FileSpreadsheet size={22} aria-hidden="true" />
        )}
        <div>
          <strong>{statusLabels[job.status] || job.status}</strong>
          <small>{date(job.created_at, true)}</small>
        </div>
      </div>
      {processing && (
        <p>
          Puedes seguir consultando la app. La versión anterior se conserva hasta terminar. Mantén
          Allin encendido.
        </p>
      )}
      {job.status === 'receiving' && (
        <p>
          Para retomar la carga, selecciona de nuevo estos archivos: {job.selected_files.join(', ')}
          .
        </p>
      )}
      {job.status === 'completed' && (
        <p>
          Los datos nuevos están disponibles. Actualiza las consultas que mantengas abiertas para
          verlos.
        </p>
      )}
      {job.error_message && (
        <p className="notice error" role="alert">
          {job.error_message}
        </p>
      )}
    </>
  );
}

function ImportReviewReport({ job }: { job: ImportJob }) {
  const completed = completedImport(job.status);
  return (
    <>
      {completed || job.status === 'cancelled' ? (
        <details className="import-help">
          <summary>Ver revisión de esta carga</summary>
          <ImportReport job={job} />
        </details>
      ) : (
        <ImportReport job={job} />
      )}
    </>
  );
}

const discards = new Set(['receiving', 'queued', 'ready']);

function ConfirmImportButton({
  job,
  writeLocked,
  acknowledged,
  action,
}: Pick<ReviewProps, 'job' | 'writeLocked' | 'acknowledged' | 'action'>) {
  return (
    <button
      className="button primary"
      disabled={writeLocked || !acknowledged || Boolean(job.report.errors?.length)}
      onClick={() => void action('confirmar', acknowledged)}
    >
      Aplicar actualización
    </button>
  );
}

function ImportReviewActions({
  job,
  writeLocked,
  acknowledged,
  setAcknowledged,
  action,
}: Omit<ReviewProps, 'writable'>) {
  const ready = job.status === 'ready';
  const receiving = job.status === 'receiving';
  const discardable = discards.has(job.status);
  return (
    <>
      {ready && (
        <label className="import-ack">
          <input
            type="checkbox"
            checked={acknowledged}
            onChange={(event) => setAcknowledged(event.target.checked)}
          />
          Confirmo que son bases completas y revisé las fechas, cantidades y advertencias
          anteriores.
        </label>
      )}
      <div className="import-actions">
        {ready && (
          <ConfirmImportButton
            job={job}
            writeLocked={writeLocked}
            acknowledged={acknowledged}
            action={action}
          />
        )}
        {receiving && job.uploaded_files.length === job.selected_files.length && (
          <button
            className="button primary"
            disabled={writeLocked}
            onClick={() => void action('validar', acknowledged)}
          >
            Revisar archivos cargados
          </button>
        )}
        {discardable && (
          <button
            className="button secondary"
            disabled={writeLocked}
            onClick={() => void action('descartar', acknowledged)}
          >
            Descartar esta carga
          </button>
        )}
      </div>
    </>
  );
}

export function ImportReview(props: ReviewProps) {
  return (
    <section className="import-panel import-review" aria-label="Estado de importación">
      <ImportReviewStatus job={props.job} />
      <ImportReviewReport job={props.job} />
      {props.writable && <ImportReviewActions {...props} />}
    </section>
  );
}
