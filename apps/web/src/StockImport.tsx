import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { FileSpreadsheet, Upload } from 'lucide-react';
import { ApiError, appApi, date, number } from './api';
import { navigate, useLocation } from './navigation';
import { useDraft } from './NavigationGuard';
import { ErrorBox } from './ui';
import { canWrite } from './session';
import { stockWarehouseLabel } from './stockWarehouses';
import './styles/stock.css';

type Job = {
  id: string;
  status: string;
  error_message: string | null;
  report: {
    row_count?: number;
    warehouses?: string[];
    units?: string[];
    warnings?: string[];
    stock_snapshot_id?: string;
    stock_metadata?: {
      captured_at: string;
      timezone: string;
      scope: { kind: string; warehouse: string };
    };
  };
};
const base = '/preventivos/importaciones/excel';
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

export default function StockImport() {
  const client = useQueryClient();
  const location = useLocation(),
    params = new URL(location, window.location.origin).searchParams;
  const jobId = params.get('stockJob');
  const [file, setFile] = useState<File | null>(null),
    [captured, setCaptured] = useState(''),
    [timezone, setTimezone] = useState('America/Lima');
  const [warnings, setWarnings] = useState(false),
    [confirmed, setConfirmed] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState<Error | null>(null),
    [uncertain, setUncertain] = useState(false);
  const release = useDraft(Boolean(!jobId && (file || captured)));
  const history = useQuery({
    queryKey: ['stock-import-history'],
    queryFn: ({ signal }) => appApi<{ jobs: Job[] }>(base + '?kind=stock', { signal }),
    refetchOnWindowFocus: false,
  });
  const job = useQuery({
    queryKey: ['stock-import', jobId],
    queryFn: ({ signal }) => appApi<Job>(`${base}/${jobId}`, { signal }),
    enabled: Boolean(jobId),
    refetchInterval: (q) =>
      ['queued', 'validating', 'approved', 'importing'].includes(q.state.data?.status || '')
        ? 1500
        : false,
    refetchOnWindowFocus: false,
  });
  useEffect(() => {
    setWarnings(false);
    setConfirmed(false);
  }, [jobId]);
  function select(id: string) {
    release();
    setUncertain(false);
    navigate('/app/datos/importaciones?tipo=stock&stockJob=' + id, false);
  }
  async function action(run: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await run();
    } catch (e) {
      const failure = e instanceof Error ? e : new Error('No se completó la operación.');
      setError(failure);
      if (failure instanceof ApiError && failure.uncertain) setUncertain(true);
    } finally {
      setBusy(false);
    }
  }
  async function upload() {
    if (!file || !captured) return;
    // The datetime-local belongs to the selected zone, not the workstation zone.
    // The API validates the offset and named zone together.
    const localTime = captured.length === 16 ? `${captured}:00` : captured;
    const instant = timezone === 'America/Lima' ? `${localTime}-05:00` : `${localTime}Z`;
    const created = await appApi<Job>(base, {
      method: 'POST',
      body: JSON.stringify({
        selected_files: ['stock.xlsx'],
        stock_metadata: {
          captured_at: instant,
          timezone,
          scope: { kind: 'all', warehouse: '' },
        },
      }),
    });
    select(created.id);
    await appApi(`${base}/${created.id}/archivos/stock.xlsx`, { method: 'PUT', body: file });
    await appApi(`${base}/${created.id}/validar`, { method: 'POST' });
    await client.invalidateQueries({ queryKey: ['stock-import', created.id] });
    setFile(null);
    await history.refetch();
  }
  return (
    <section className="stock-workspace">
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
        <a className="active" href="/app/datos/importaciones?tipo=stock">
          Stock
        </a>
      </nav>
      {error && <ErrorBox error={error} />}
      {uncertain && (
        <div className="notice" role="alert">
          No se confirmó el resultado. El envío está bloqueado para evitar duplicados.{' '}
          <button
            className="link-button"
            onClick={() => {
              void job.refetch();
              void history.refetch();
            }}
          >
            Revisar estado e historial
          </button>
        </div>
      )}
      {!jobId ? (
        <form
          className="stock-section stock-import-form"
          onSubmit={(e) => {
            e.preventDefault();
            void action(upload);
          }}
        >
          <label>
            Excel de stock
            <input
              type="file"
              accept=".xlsx"
              required
              disabled={!canWrite() || busy}
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
          </label>
          <div className="stock-filters">
            <label>
              Fecha y hora real de captura
              <input
                type="datetime-local"
                required
                value={captured}
                onChange={(e) => setCaptured(e.target.value)}
                disabled={!canWrite() || busy}
              />
            </label>
            <label>
              Zona horaria
              <select
                value={timezone}
                onChange={(e) => setTimezone(e.target.value)}
                disabled={!canWrite() || busy}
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
              Tipo · Producto · Descripción · Unidad · Depósito · Sector · Stock · Equivalente ·
              Desc. Equivalente · Serie · Atributo.
            </p>
          </details>
          <p className="stock-muted">La fecha corresponde a la captura del ERP.</p>
          <button
            className="button primary"
            disabled={!canWrite() || busy || uncertain || !file || !captured}
          >
            <Upload size={17} />
            {busy ? 'Cargando…' : 'Subir y revisar'}
          </button>
        </form>
      ) : (
        <div className="stock-section">
          {job.isError ? (
            <ErrorBox error={job.error} retry={() => void job.refetch()} />
          ) : job.isPending ? (
            <p>Consultando revisión…</p>
          ) : (
            <>
              <h2>{statuses[job.data.status] || job.data.status}</h2>
              {job.data.error_message && <p className="notice error">{job.data.error_message}</p>}
              {job.data.report.row_count !== undefined && (
                <div className="stock-kpis">
                  <div>
                    <span>Filas originales</span>
                    <strong>{number(job.data.report.row_count)}</strong>
                  </div>
                  <div>
                    <span>Depósitos</span>
                    <strong>{job.data.report.warehouses?.length || 0}</strong>
                  </div>
                </div>
              )}
              {job.data.report.stock_metadata && (
                <p>
                  Captura: {date(job.data.report.stock_metadata.captured_at)} ·{' '}
                  {job.data.report.stock_metadata.timezone} · Alcance:{' '}
                  {job.data.report.stock_metadata.scope.kind === 'all'
                    ? 'Todas las sedes'
                    : job.data.report.stock_metadata.scope.kind === 'warehouse'
                      ? stockWarehouseLabel(job.data.report.stock_metadata.scope.warehouse)
                      : 'Parcial'}
                </p>
              )}
              {!!job.data.report.warehouses?.length && (
                <p className="stock-muted">
                  Depósitos: {job.data.report.warehouses?.map(stockWarehouseLabel).join(', ')}
                </p>
              )}
              {!!job.data.report.warnings?.length && (
                <ul className="stock-import-warnings">
                  {job.data.report.warnings.map((w) => (
                    <li key={w}>{w}</li>
                  ))}
                </ul>
              )}
              {job.data.status === 'ready' && (
                <>
                  <label className="stock-check">
                    <input
                      type="checkbox"
                      checked={confirmed}
                      onChange={(e) => setConfirmed(e.target.checked)}
                    />{' '}
                    Confirmo la fecha de esta captura.
                  </label>
                  {!!job.data.report.warnings?.length && (
                    <label className="stock-check">
                      <input
                        type="checkbox"
                        checked={warnings}
                        onChange={(e) => setWarnings(e.target.checked)}
                      />{' '}
                      Revisé las advertencias; las posiciones dudosas quedarán por revisar.
                    </label>
                  )}
                  <div className="stock-actions">
                    <button
                      className="button primary"
                      disabled={
                        !canWrite() ||
                        busy ||
                        uncertain ||
                        !confirmed ||
                        (!!job.data.report.warnings?.length && !warnings)
                      }
                      onClick={() =>
                        void action(async () => {
                          await appApi(`${base}/${jobId}/confirmar`, {
                            method: 'POST',
                            body: JSON.stringify({
                              capture_confirmed: true,
                              accept_warnings: warnings,
                            }),
                          });
                          await job.refetch();
                        })
                      }
                    >
                      Guardar captura
                    </button>
                    <button
                      className="button secondary"
                      disabled={!canWrite() || busy || uncertain}
                      onClick={() =>
                        void action(async () => {
                          await appApi(`${base}/${jobId}/descartar`, { method: 'POST' });
                          await job.refetch();
                        })
                      }
                    >
                      Descartar
                    </button>
                  </div>
                </>
              )}
              {job.data.status === 'receiving' && (
                <>
                  <p>La captura está creada. Puedes reanudar la subida con el mismo Excel.</p>
                  <input
                    aria-label="Excel para reanudar"
                    type="file"
                    accept=".xlsx"
                    onChange={(e) => setFile(e.target.files?.[0] || null)}
                  />
                  <button
                    className="button secondary"
                    disabled={!canWrite() || busy || uncertain || !file}
                    onClick={() =>
                      void action(async () => {
                        await appApi(`${base}/${jobId}/archivos/stock.xlsx`, {
                          method: 'PUT',
                          body: file!,
                        });
                        await appApi(`${base}/${jobId}/validar`, { method: 'POST' });
                        await job.refetch();
                      })
                    }
                  >
                    Reanudar revisión
                  </button>
                  <button
                    className="link-button"
                    disabled={!canWrite() || busy || uncertain}
                    onClick={() =>
                      void action(async () => {
                        await appApi(`${base}/${jobId}/descartar`, { method: 'POST' });
                        await job.refetch();
                      })
                    }
                  >
                    Descartar captura
                  </button>
                </>
              )}
              {['completed', 'unchanged'].includes(job.data.status) && (
                <p className="notice success">
                  La captura está guardada. El worker preparará la cobertura sin reemplazar otras
                  fuentes.
                </p>
              )}
              {['completed', 'unchanged', 'cancelled', 'failed'].includes(job.data.status) && (
                <a className="button secondary" href="/app/datos/importaciones?tipo=stock">
                  Nueva captura
                </a>
              )}
            </>
          )}
        </div>
      )}
      <section className="stock-section">
        <h2>Capturas recientes</h2>
        {history.isError ? (
          <ErrorBox error={history.error} retry={() => void history.refetch()} />
        ) : (
          <div className="stock-detail-rows">
            {history.data?.jobs.map((item) => (
              <button className="stock-history-row" key={item.id} onClick={() => select(item.id)}>
                <strong>
                  {item.report.stock_metadata
                    ? date(item.report.stock_metadata.captured_at)
                    : 'Captura de stock'}
                </strong>
                <span>{statuses[item.status] || item.status}</span>
              </button>
            ))}
            {!history.isPending && !history.data?.jobs.length && <p>Sin capturas manuales.</p>}
          </div>
        )}
      </section>
    </section>
  );
}
