import { FileSpreadsheet, Upload } from 'lucide-react';
import { date, number } from './api';
import { canWrite } from './session';
import { useStockImport, type StockImportJob } from './StockImportFlow';
import { stockWarehouseLabel } from './stockWarehouses';
import { ErrorBox } from './ui';
import './styles/stock.css';

const importHref = '/app/datos/importaciones?tipo=stock';
const statuses: Record<string, string> = {
  receiving: 'Pendiente de subir el archivo',
  queued: 'En espera de revisión',
  validating: 'Revisando Excel',
  ready: 'Listo para confirmar',
  approved: 'En espera de guardar',
  importing: 'Guardando captura',
  completed: 'Stock guardado',
  unchanged: 'Captura ya guardada',
  failed: 'No se guardó la captura',
  cancelled: 'Captura descartada',
};
const savedStatuses = new Set(['completed', 'unchanged']);
const finishedStatuses = new Set([...savedStatuses, 'cancelled', 'failed']);

type StockImportState = ReturnType<typeof useStockImport>;

function StockImportHeader() {
  return (
    <>
      <header className="page-heading">
        <div className="page-title-group">
          <span className="page-title-icon">
            <FileSpreadsheet size={26} />
          </span>
          <div>
            <h1>Importar stock</h1>
            <p>Guarda una captura independiente del inventario.</p>
          </div>
        </div>
        <a className="button secondary" href="/app/datos/stock">
          Ver Stock y cobertura
        </a>
      </header>
      <nav className="stock-tabs" aria-label="Tipo de importación">
        <a href="/app/datos/importaciones">Fuentes de la app</a>
        <a className="active" href={importHref}>
          Stock
        </a>
      </nav>
    </>
  );
}

function StockImportNotices({ state }: { state: StockImportState }) {
  return (
    <>
      {state.error && <ErrorBox error={state.error} />}
      {state.uncertain && (
        <div className="notice" role="alert">
          No se confirmó el resultado. El envío está bloqueado para evitar duplicados.{' '}
          <button className="link-button" onClick={state.recover}>
            Revisar estado e historial
          </button>
        </div>
      )}
    </>
  );
}

function StockUploadForm({ state, readOnly }: { state: StockImportState; readOnly: boolean }) {
  const { busy, uncertain, file, captured, timezone, setFile, setCaptured, setTimezone, upload } =
    state;
  const editingDisabled = readOnly || busy;
  return (
    <form
      className="stock-section stock-import-form"
      onSubmit={(event) => {
        event.preventDefault();
        upload();
      }}
    >
      <label>
        Excel de stock
        <input
          type="file"
          accept=".xlsx"
          required
          disabled={editingDisabled}
          onChange={(event) => setFile(event.target.files?.[0] || null)}
        />
      </label>
      <div className="stock-filters">
        <label>
          Fecha y hora real de captura
          <input
            type="datetime-local"
            required
            value={captured}
            onChange={(event) => setCaptured(event.target.value)}
            disabled={editingDisabled}
          />
        </label>
        <label>
          Zona horaria
          <select
            value={timezone}
            onChange={(event) => setTimezone(event.target.value)}
            disabled={editingDisabled}
          >
            <option value="America/Lima">Lima (UTC−05:00)</option>
            <option value="UTC">UTC</option>
          </select>
        </label>
      </div>
      <p className="stock-muted">Reporte completo de todas las sedes.</p>
      <details>
        <summary>Formato del Excel</summary>
        <p>Una hoja con estas columnas exactas:</p>
        <p>
          Tipo · Producto · Descripción · Unidad · Depósito · Sector · Stock · Equivalente · Desc.
          Equivalente · Serie · Atributo.
        </p>
      </details>
      <p className="stock-muted">La fecha corresponde a la captura del ERP.</p>
      <button
        className="button primary"
        disabled={editingDisabled || uncertain || !file || !captured}
      >
        <Upload size={17} />
        {busy ? 'Cargando…' : 'Subir y revisar'}
      </button>
    </form>
  );
}

type ImportMetadata = NonNullable<StockImportJob['report']['stock_metadata']>;
function scopeDescription({ scope }: ImportMetadata) {
  if (scope.kind === 'all') return 'Todas las sedes';
  if (scope.kind === 'warehouse') return stockWarehouseLabel(scope.warehouse);
  return 'Parcial';
}

function StockReportCounts({ report }: { report: StockImportJob['report'] }) {
  if (report.row_count === undefined) return null;
  return (
    <div className="stock-kpis">
      <div>
        <span>Filas originales</span>
        <strong>{number(report.row_count)}</strong>
      </div>
      <div>
        <span>Depósitos</span>
        <strong>{report.warehouses?.length || 0}</strong>
      </div>
    </div>
  );
}

function StockImportReport({ job }: { job: StockImportJob }) {
  const { stock_metadata, warnings, warehouses } = job.report;
  return (
    <>
      <h2>{statuses[job.status] || job.status}</h2>
      {job.error_message && <p className="notice error">{job.error_message}</p>}
      <StockReportCounts report={job.report} />
      {stock_metadata && (
        <p>
          Captura: {date(stock_metadata.captured_at)} · {stock_metadata.timezone} · Alcance:{' '}
          {scopeDescription(stock_metadata)}
        </p>
      )}
      {!!warehouses?.length && (
        <p className="stock-muted">Depósitos: {warehouses.map(stockWarehouseLabel).join(', ')}</p>
      )}
      {!!warnings?.length && (
        <ul className="stock-import-warnings">
          {warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}
    </>
  );
}

function ReadyStockActions({
  state,
  blocked,
  hasWarnings,
}: {
  state: StockImportState;
  blocked: boolean;
  hasWarnings: boolean;
}) {
  return (
    <>
      <label className="stock-check">
        <input
          type="checkbox"
          checked={state.confirmed}
          onChange={(event) => state.setConfirmed(event.target.checked)}
        />{' '}
        Confirmo la fecha de esta captura.
      </label>
      {hasWarnings && (
        <label className="stock-check">
          <input
            type="checkbox"
            checked={state.warnings}
            onChange={(event) => state.setWarnings(event.target.checked)}
          />{' '}
          Revisé las advertencias; las posiciones dudosas quedarán por revisar.
        </label>
      )}
      <div className="stock-actions">
        <button
          className="button primary"
          disabled={blocked || !state.confirmed || (hasWarnings && !state.warnings)}
          onClick={state.confirm}
        >
          Guardar captura
        </button>
        <button className="button secondary" disabled={blocked} onClick={state.discard}>
          Descartar
        </button>
      </div>
    </>
  );
}

function ReceivingStockActions({ state, blocked }: { state: StockImportState; blocked: boolean }) {
  return (
    <>
      <p>La captura está creada. Puedes reanudar la subida con el mismo Excel.</p>
      <input
        aria-label="Excel para reanudar"
        type="file"
        accept=".xlsx"
        onChange={(event) => state.setFile(event.target.files?.[0] || null)}
      />
      <button className="button secondary" disabled={blocked || !state.file} onClick={state.resume}>
        Reanudar revisión
      </button>
      <button className="link-button" disabled={blocked} onClick={state.discard}>
        Descartar captura
      </button>
    </>
  );
}

function StockJobOutcome({ status }: { status: string }) {
  return (
    <>
      {savedStatuses.has(status) && (
        <p className="notice success">
          La captura está guardada. El worker preparará la cobertura sin reemplazar otras fuentes.
        </p>
      )}
      {finishedStatuses.has(status) && (
        <a className="button secondary" href={importHref}>
          Nueva captura
        </a>
      )}
    </>
  );
}

function StockJobReview({ state, readOnly }: { state: StockImportState; readOnly: boolean }) {
  const { job, busy, uncertain } = state;
  if (job.isError) return <ErrorBox error={job.error} retry={() => void job.refetch()} />;
  if (job.isPending) return <p>Consultando revisión…</p>;
  const data = job.data;
  const blocked = readOnly || busy || uncertain;
  return (
    <>
      <StockImportReport job={data} />
      {data.status === 'ready' && (
        <ReadyStockActions
          state={state}
          blocked={blocked}
          hasWarnings={!!data.report.warnings?.length}
        />
      )}
      {data.status === 'receiving' && <ReceivingStockActions state={state} blocked={blocked} />}
      <StockJobOutcome status={data.status} />
    </>
  );
}

function StockImportHistory({ state }: { state: StockImportState }) {
  const { history, select } = state;
  const entries = history.data?.jobs || [];
  return (
    <section className="stock-section">
      <h2>Capturas recientes</h2>
      {history.isError ? (
        <ErrorBox error={history.error} retry={() => void history.refetch()} />
      ) : (
        <div className="stock-detail-rows">
          {entries.map((item) => (
            <button className="stock-history-row" key={item.id} onClick={() => select(item.id)}>
              <strong>
                {item.report.stock_metadata
                  ? date(item.report.stock_metadata.captured_at)
                  : 'Captura de stock'}
              </strong>
              <span>{statuses[item.status] || item.status}</span>
            </button>
          ))}
          {!history.isPending && !entries.length && <p>Sin capturas manuales.</p>}
        </div>
      )}
    </section>
  );
}

export default function StockImport() {
  const state = useStockImport();
  const readOnly = !canWrite();
  return (
    <section className="stock-workspace">
      <StockImportHeader />
      <StockImportNotices state={state} />
      {state.jobId ? (
        <div className="stock-section">
          <StockJobReview state={state} readOnly={readOnly} />
        </div>
      ) : (
        <StockUploadForm state={state} readOnly={readOnly} />
      )}
      <StockImportHistory state={state} />
    </section>
  );
}
