import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { Check, ChevronRight, FileSpreadsheet, History, RefreshCw, Upload } from 'lucide-react';
import { api, date, number, type Batch } from './api';
import { Empty, ErrorBox, Modal } from './ui';
import { navigate, useLocation } from './navigation';
import { canWrite } from './session';
import './styles/excel-import.css';

interface ImportJob {
  id: string;
  status: string;
  selected_files: string[];
  uploaded_files: string[];
  error_message: string | null;
  created_at: string;
  completed_at?: string | null;
  result_batch_id?: string | null;
  report: {
    sites?: {
      column_present: boolean;
      sites: { value: string; label: string }[];
      missing_rows: number;
      unmapped_sites: string[];
    };
    base_batch_key?: string;
    files?: { file_name: string; origin: string }[];
    errors?: string[];
    warnings?: string[];
    tables?: {
      source: string;
      row_count: number;
      previous_row_count: number | null;
      last_date: string | null;
      last_valid_date: string | null;
      invalid_rows: number;
    }[];
  };
}
interface Catalog {
  file_names: string[];
  max_file_bytes: number;
  jobs: ImportJob[];
}
const statusLabels: Record<string, string> = {
  receiving: 'Cargando archivos',
  queued: 'En espera de revisión',
  validating: 'Revisando Excel',
  ready: 'Listo para tu confirmación',
  approved: 'En espera de importación',
  importing: 'Importando y recalculando',
  completed: 'Actualización completada',
  unchanged: 'Sin cambios: estos archivos ya están en la app',
  failed: 'No se aplicó la importación',
  cancelled: 'Importación descartada',
};

const sourceLabels: Record<string, string> = {
  'BD_Flota_Allin.xlsx': 'Flota',
  'BD_Kilometraje_Allin.xlsx': 'Kilometraje',
  'BD_SalidasERP.xlsx': 'Salidas ERP',
  'BD_Maestro_Componentes.xlsx': 'Maestro de componentes',
  'BD_Plan_Componentes_Familia.xlsx': 'Planes preventivos',
  'BD_Historico_Preventivo_Allin.xlsx': 'Histórico preventivo',
  'Parametros.xlsx': 'Parámetros',
};
const processingStates = ['queued', 'validating', 'approved', 'importing'];
const tableLabels: Record<string, string> = {
  Salidas: 'Salidas ERP',
  Maestro: 'Maestro de componentes',
  PlanComponentes: 'Repuestos y trabajos del plan',
  PlanSecuencia: 'Secuencia de MP',
  PlanEspeciales: 'MP especiales',
  PlanEngrase: 'Plan de engrase',
  HistoricoPreventivo: 'Histórico preventivo',
  Parametros: 'Parámetros',
};

function ImportReport({ job }: { job: ImportJob }) {
  return (
    <div className="import-report">
      {!!job.report.tables?.length && (
        <div className="table-scroll">
          <table>
            <caption>Revisión del contenido que se usará</caption>
            <thead>
              <tr>
                <th>Base</th>
                <th>Filas anteriores</th>
                <th>Filas del Excel</th>
                <th>Última fecha</th>
                <th>Última fecha válida</th>
                <th>Filas con error</th>
              </tr>
            </thead>
            <tbody>
              {job.report.tables.map((table) => (
                <tr key={table.source}>
                  <td>
                    <strong>{tableLabels[table.source] || table.source}</strong>
                  </td>
                  <td>{number(table.previous_row_count)}</td>
                  <td>{number(table.row_count)}</td>
                  <td>{date(table.last_date)}</td>
                  <td>{date(table.last_valid_date)}</td>
                  <td className={table.invalid_rows ? 'import-invalid' : ''}>
                    {number(table.invalid_rows)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {!!job.report.files?.length && (
        <details className="import-help">
          <summary>Qué archivos se reemplazan y cuáles se conservan</summary>
          <ul className="import-source-list">
            {job.report.files.map((file) => (
              <li key={file.file_name}>
                <div>
                  <strong>{sourceLabels[file.file_name] || file.file_name}</strong>
                  <small>{file.file_name}</small>
                </div>
                <span
                  className={`import-origin ${file.origin === 'uploaded' ? 'replacement' : ''}`}
                >
                  {file.origin === 'uploaded' ? 'Se reemplaza' : 'Se conserva'}
                </span>
              </li>
            ))}
          </ul>
          {job.report.base_batch_key && <p>Lote de origen: {job.report.base_batch_key}</p>}
        </details>
      )}
      {job.report.sites && (
        <section className="notice">
          <strong>Sedes de las salidas</strong>
          <p>
            {job.report.sites.column_present
              ? job.report.sites.sites.map((s) => s.label).join(' · ')
              : 'Columna Sede ausente; se conservarán como Sin sede'}
          </p>
          <small>{number(job.report.sites.missing_rows)} filas sin sede</small>
          {!!job.report.sites.unmapped_sites.length && (
            <p>Sin depósito asociado: {job.report.sites.unmapped_sites.join(', ')}</p>
          )}
        </section>
      )}
      {!!job.report.errors?.length && (
        <div className="notice error" role="alert">
          <strong>Errores que impiden aplicar</strong>
          <ul>
            {job.report.errors.map((message) => (
              <li key={message}>{message}</li>
            ))}
          </ul>
        </div>
      )}
      {!!job.report.warnings?.length && (
        <div className="notice" role="alert">
          <strong>Revisa antes de aplicar</strong>
          <ul>
            {job.report.warnings.map((message) => (
              <li key={message}>{message}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export function ExcelImport({ workspace = false }: { workspace?: boolean }) {
  const client = useQueryClient();
  const location = useLocation();
  const params = new URLSearchParams(location.split('?')[1]);
  const history = workspace && params.get('importView') === 'history';
  const selected = workspace ? params.get('importJob') : null;
  const writable = canWrite();
  function update(values: Record<string, string | null>) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(values)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    navigate(window.location.pathname + (next.size ? `?${next}` : ''), false);
  }
  const [files, setFiles] = useState<File[]>([]);
  const fileInput = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState('');
  const [error, setError] = useState<Error | null>(null);
  const [acknowledged, setAcknowledged] = useState(false);
  const catalog = useQuery({
    queryKey: ['excel-imports'],
    queryFn: ({ signal }) => api<Catalog>('/importaciones/excel', { signal }),
    refetchInterval: (query) =>
      processingStates.includes(query.state.data?.jobs[0]?.status || '') ? 2000 : false,
    refetchOnWindowFocus: false,
  });
  const batches = useQuery({
    queryKey: ['batches'],
    queryFn: ({ signal }) => api<Batch[]>('/importaciones', { signal }),
    enabled: history,
  });
  const knownJob = catalog.data?.jobs.find((item) => item.id === selected);
  const detail = useQuery({
    queryKey: ['excel-import-detail', selected],
    queryFn: ({ signal }) =>
      api<ImportJob>(`/importaciones/excel/${encodeURIComponent(selected!)}`, { signal }),
    enabled: !!selected && !knownJob && !catalog.isPending,
  });
  const selectedJob = knownJob || detail.data;
  const selectedBatch = batches.data?.find((batch) => batch.id === selectedJob?.result_batch_id);
  const job = catalog.data?.jobs[0];
  const active =
    !!job &&
    ['receiving', 'queued', 'validating', 'ready', 'approved', 'importing'].includes(job.status);
  const processing =
    !!job && ['queued', 'validating', 'approved', 'importing'].includes(job.status);
  useEffect(() => {
    setAcknowledged(false);
    if (job?.status === 'completed') {
      void client.invalidateQueries({ queryKey: ['panel'] });
      void client.invalidateQueries({ queryKey: ['batches'] });
      void client.invalidateQueries({ queryKey: ['alerts'] });
    }
  }, [job?.id, job?.status, client]);

  async function upload() {
    if (!files.length || !catalog.data || !writable || busy) return;
    setError(null);
    setBusy(true);
    try {
      let current = job?.status === 'receiving' ? job : undefined;
      const names = files.map((file) => file.name);
      if (
        new Set(names).size !== names.length ||
        names.some((name) => !catalog.data.file_names.includes(name))
      ) {
        throw new Error(
          'Selecciona las bases con sus nombres originales. Consulta la lista de archivos admitidos.',
        );
      }
      if (files.some((file) => file.size > catalog.data.max_file_bytes)) {
        throw new Error('Cada Excel puede pesar como máximo 64 MB.');
      }
      const expectedFiles = current?.selected_files;
      if (
        expectedFiles &&
        (names.length !== expectedFiles.length ||
          names.some((name) => !expectedFiles.includes(name)))
      ) {
        throw new Error(
          'Para continuar, selecciona los mismos archivos indicados abajo. O descarta esta carga y comienza otra.',
        );
      }
      if (!current) {
        current = await api<ImportJob>('/importaciones/excel', {
          method: 'POST',
          body: JSON.stringify({ selected_files: names }),
        });
      }
      for (const [index, file] of files.entries()) {
        setProgress(`Cargando ${index + 1} de ${files.length}: ${file.name}`);
        await api(`/importaciones/excel/${current.id}/archivos/${encodeURIComponent(file.name)}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/octet-stream' },
          body: file,
          signal: AbortSignal.timeout(120_000),
        });
      }
      await api(`/importaciones/excel/${current.id}/validar`, { method: 'POST' });
      setFiles([]);
      if (fileInput.current) fileInput.current.value = '';
    } catch (cause) {
      setError(cause instanceof Error ? cause : new Error('No se pudo cargar el archivo.'));
    } finally {
      setBusy(false);
      setProgress('');
      await catalog.refetch();
    }
  }

  async function action(name: 'confirmar' | 'descartar' | 'validar') {
    if (!job || !writable || busy) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/importaciones/excel/${job.id}/${name}`, {
        method: 'POST',
        ...(name === 'confirmar'
          ? {
              body: JSON.stringify({
                complete_sources: acknowledged,
                accept_warnings: acknowledged,
              }),
            }
          : {}),
      });
    } catch (cause) {
      setError(cause instanceof Error ? cause : new Error('No se pudo completar la solicitud.'));
    } finally {
      setBusy(false);
      await catalog.refetch();
    }
  }

  const Heading = workspace ? 'h1' : 'h2';
  const completed = job?.status === 'completed' || job?.status === 'unchanged';
  const step = completed
    ? files.length
      ? 0
      : 3
    : job && ['approved', 'importing'].includes(job.status)
      ? 2
      : job && job.status !== 'receiving'
        ? 1
        : 0;
  return (
    <section
      className={`excel-import ${workspace ? 'import-workspace' : ''}`}
      aria-labelledby="excel-import-title"
    >
      <header className={workspace ? 'page-heading' : 'section-heading'}>
        <div className="page-title-group">
          <span className="page-title-icon">
            <FileSpreadsheet size={26} aria-hidden="true" />
          </span>
          <div>
            <Heading id="excel-import-title">
              {workspace ? 'Importaciones' : 'Actualizar desde Excel'}
            </Heading>
            <p>Actualiza las bases de Excel y revisa sus resultados antes de aplicarlas.</p>
          </div>
        </div>
        {workspace && (
          <button
            className="button secondary"
            disabled={busy || catalog.isFetching}
            onClick={() => {
              void catalog.refetch();
              if (history) void batches.refetch();
            }}
          >
            <RefreshCw size={18} aria-hidden="true" /> Actualizar estado
          </button>
        )}
      </header>
      {workspace && (
        <nav className="import-navigation" aria-label="Vistas de importaciones">
          <a
            href="?importView=update"
            aria-current={!history ? 'page' : undefined}
            onClick={(event) => {
              if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
              event.preventDefault();
              update({ importView: null, importJob: null });
            }}
          >
            <Upload size={18} aria-hidden="true" /> Actualizar desde Excel
          </a>
          <a
            href="?importView=history"
            aria-current={history ? 'page' : undefined}
            onClick={(event) => {
              if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
              event.preventDefault();
              update({ importView: 'history', importJob: null });
            }}
          >
            <History size={18} aria-hidden="true" /> Historial
          </a>
        </nav>
      )}
      {catalog.error && <ErrorBox error={catalog.error} retry={() => void catalog.refetch()} />}
      {error && <ErrorBox error={error} />}
      {catalog.isPending && <Empty title="Cargando importaciones…" />}
      {history ? (
        <>
          <section className="import-panel">
            <div className="import-section-heading">
              <h2>Últimas cargas</h2>
              <span>Hasta 20 cargas recientes</span>
            </div>
            {!catalog.isPending && !catalog.error && !catalog.data?.jobs.length && (
              <Empty title="No hay cargas registradas" />
            )}
            {!!catalog.data?.jobs.length && (
              <div className="table-scroll">
                <table className="import-history-table">
                  <thead>
                    <tr>
                      <th>Fecha</th>
                      <th>Archivos</th>
                      <th>Estado</th>
                      <th>
                        <span className="sr-only">Detalle</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {catalog.data.jobs.map((item) => (
                      <tr key={item.id} onClick={() => update({ importJob: item.id })}>
                        <td>
                          <button
                            id={`import-job-${item.id}`}
                            className="import-row-link"
                            onClick={(event) => {
                              event.stopPropagation();
                              update({ importJob: item.id });
                            }}
                            aria-label={`Abrir importación del ${date(item.created_at, true)}`}
                          >
                            {date(item.created_at, true)}
                          </button>
                        </td>
                        <td>
                          {item.selected_files
                            .map((name) => sourceLabels[name] || name)
                            .join(' · ')}
                        </td>
                        <td>
                          <span className={`import-status import-status-${item.status}`}>
                            {statusLabels[item.status] || item.status}
                          </span>
                        </td>
                        <td>
                          <ChevronRight size={18} aria-hidden="true" />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
          <section className="import-panel">
            <div className="import-section-heading">
              <h2>Lotes recientes</h2>
              <span>Hasta 50 lotes</span>
            </div>
            {batches.error ? (
              <ErrorBox error={batches.error} retry={() => void batches.refetch()} />
            ) : batches.isPending ? (
              <Empty title="Cargando lotes…" />
            ) : !batches.data?.length ? (
              <Empty title="No hay lotes registrados" />
            ) : (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Lote</th>
                      <th>Estado</th>
                      <th>Filas</th>
                      <th>Creación de la fuente</th>
                      <th>Publicación</th>
                    </tr>
                  </thead>
                  <tbody>
                    {batches.data.map((batch) => (
                      <tr key={batch.id}>
                        <td>{batch.batch_key}</td>
                        <td>
                          {(
                            {
                              published: 'Publicado',
                              imported: 'Importado',
                              staged: 'En preparación',
                              failed: 'Fallido',
                            } as Record<string, string>
                          )[batch.status] || batch.status}
                        </td>
                        <td>{number(batch.row_count)}</td>
                        <td>{date(batch.source_created_at, true)}</td>
                        <td>{date(batch.published_at, true)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      ) : (
        <>
          <ol className="import-steps" aria-label="Pasos de actualización">
            {['Elegir archivos', 'Revisar contenido', 'Aplicar actualización'].map(
              (label, index) => (
                <li
                  key={label}
                  className={index < step ? 'done' : index === step ? 'current' : ''}
                  aria-current={index === step ? 'step' : undefined}
                >
                  <span aria-hidden="true">{index < step ? <Check size={16} /> : index + 1}</span>
                  {label}
                </li>
              ),
            )}
          </ol>
          <section className="import-panel">
            <div className="import-section-heading">
              <h2>Archivos a actualizar</h2>
              <span>
                .xlsx · hasta{' '}
                {number((catalog.data?.max_file_bytes || 64 * 1024 * 1024) / 1024 / 1024)} MB por
                archivo
              </span>
            </div>
            <p className="import-rule">
              Carga la <strong>base completa</strong> de cada archivo. Los archivos no seleccionados
              se conservan.
            </p>
            {!writable && (
              <p className="notice">
                Tu perfil permite consultar el historial. La carga requiere permisos de edición.
              </p>
            )}
            {(!active || job?.status === 'receiving') && writable && (
              <div className="import-picker">
                <label>
                  Elegir Excel actualizados
                  <input
                    ref={fileInput}
                    type="file"
                    accept=".xlsx"
                    multiple
                    disabled={busy || !catalog.data}
                    onChange={(event) => {
                      setFiles(Array.from(event.target.files || []));
                      setError(null);
                    }}
                  />
                </label>
                <button
                  className="button primary"
                  disabled={busy || !files.length || !catalog.data}
                  onClick={() => void upload()}
                >
                  <Upload size={17} aria-hidden="true" /> Cargar y revisar
                </button>
              </div>
            )}
            {!!files.length && (
              <ul className="import-selected-files">
                {files.map((file, index) => (
                  <li key={`${file.name}-${index}`}>
                    <FileSpreadsheet size={17} aria-hidden="true" />
                    <div>
                      <strong>{sourceLabels[file.name] || file.name}</strong>
                      <small>{file.name}</small>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            {progress && <p role="status">{progress}</p>}
            <details className="import-help">
              <summary>Archivos admitidos y preparación</summary>
              <p>
                Guarda y cierra el Excel. Conserva sus tablas y encabezados originales; las filas
                nuevas deben estar dentro de la tabla. Si contiene fórmulas, recalcula y guarda sus
                resultados antes de cargarlo.
              </p>
              <ul className="import-source-list">
                {catalog.data?.file_names.map((name) => (
                  <li key={name}>
                    <FileSpreadsheet size={20} aria-hidden="true" />
                    <div>
                      <strong>{sourceLabels[name] || name}</strong>
                      <small>{name}</small>
                    </div>
                  </li>
                ))}
              </ul>
              <p>
                Tus trabajos, campañas y MP registrados en la app se conservan. No se escribe en los
                Excel originales.
              </p>
            </details>
          </section>
          {job && (
            <section className="import-panel import-review" aria-label="Estado de importación">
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
                  Puedes seguir consultando la app. La versión anterior se conserva hasta terminar.
                  Mantén Allin encendido.
                </p>
              )}
              {job.status === 'receiving' && (
                <p>
                  Para retomar la carga, selecciona de nuevo estos archivos:{' '}
                  {job.selected_files.join(', ')}.
                </p>
              )}
              {job.status === 'completed' && (
                <p>
                  Los datos nuevos están disponibles. Actualiza las consultas que mantengas abiertas
                  para verlos.
                </p>
              )}
              {job.error_message && (
                <p className="notice error" role="alert">
                  {job.error_message}
                </p>
              )}
              {completed || job.status === 'cancelled' ? (
                <details className="import-help">
                  <summary>Ver revisión de esta carga</summary>
                  <ImportReport job={job} />
                </details>
              ) : (
                <ImportReport job={job} />
              )}
              {job.status === 'ready' && writable && (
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
                {job.status === 'ready' && writable && (
                  <button
                    className="button primary"
                    disabled={busy || !acknowledged || !!job.report.errors?.length}
                    onClick={() => void action('confirmar')}
                  >
                    Aplicar actualización
                  </button>
                )}
                {job.status === 'receiving' &&
                  writable &&
                  job.uploaded_files.length === job.selected_files.length && (
                    <button
                      className="button primary"
                      disabled={busy}
                      onClick={() => void action('validar')}
                    >
                      Revisar archivos cargados
                    </button>
                  )}
                {['receiving', 'queued', 'ready'].includes(job.status) && writable && (
                  <button
                    className="button secondary"
                    disabled={busy}
                    onClick={() => void action('descartar')}
                  >
                    Descartar esta carga
                  </button>
                )}
              </div>
            </section>
          )}
        </>
      )}
      {!!selected && (
        <Modal
          title="Detalle de importación"
          description={selectedJob ? date(selectedJob.created_at, true) : 'Revisión de la carga'}
          open
          onClose={() => update({ importJob: null })}
          closeOnOutside
          returnFocusId={`import-job-${selected}`}
          wide
          className="import-detail-modal"
        >
          {selectedJob ? (
            <div className="import-detail-body">
              <span className={`import-status import-status-${selectedJob.status}`}>
                {statusLabels[selectedJob.status] || selectedJob.status}
              </span>
              <ul className="import-selected-files">
                {selectedJob.selected_files.map((name) => (
                  <li key={name}>
                    <div>
                      <strong>{sourceLabels[name] || name}</strong>
                      <small>{name}</small>
                    </div>
                  </li>
                ))}
              </ul>
              {selectedJob.error_message && (
                <p className="notice error">{selectedJob.error_message}</p>
              )}
              <ImportReport job={selectedJob} />
              {selectedJob.completed_at && (
                <p>Finalizada: {date(selectedJob.completed_at, true)}</p>
              )}
              {selectedBatch && (
                <p>
                  Lote publicado: <strong>{selectedBatch.batch_key}</strong>
                </p>
              )}
            </div>
          ) : detail.error ? (
            <ErrorBox error={detail.error} retry={() => void detail.refetch()} />
          ) : (
            <Empty title="Cargando revisión…" />
          )}
        </Modal>
      )}
    </section>
  );
}
