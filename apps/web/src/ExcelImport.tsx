import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { FileSpreadsheet, RefreshCw, Upload } from 'lucide-react';
import { api, date, number } from './api';
import { ErrorBox } from './ui';

interface ImportJob {
  id: string;
  status: string;
  selected_files: string[];
  uploaded_files: string[];
  error_message: string | null;
  created_at: string;
  report: {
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

export function ExcelImport() {
  const client = useQueryClient();
  const [files, setFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState('');
  const [error, setError] = useState<Error | null>(null);
  const [acknowledged, setAcknowledged] = useState(false);
  const catalog = useQuery({
    queryKey: ['excel-imports'],
    queryFn: ({ signal }) => api<Catalog>('/importaciones/excel', { signal }),
    refetchInterval: 3000,
  });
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
    if (!files.length || !catalog.data) return;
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
    } catch (cause) {
      setError(cause instanceof Error ? cause : new Error('No se pudo cargar el archivo.'));
    } finally {
      setBusy(false);
      setProgress('');
      await catalog.refetch();
    }
  }

  async function action(name: 'confirmar' | 'descartar' | 'validar') {
    if (!job) return;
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

  return (
    <section className="excel-import" aria-labelledby="excel-import-title">
      <div className="section-heading">
        <div>
          <h2 id="excel-import-title">
            <FileSpreadsheet size={22} /> Actualizar desde Excel
          </h2>
          <p>
            Elige los archivos que cambiaste. Revisaremos su contenido antes de actualizar la app.
          </p>
        </div>
      </div>
      <div className="notice">
        Usa la <strong>base completa</strong> de cada Excel, no solo las filas del día. Los archivos
        no seleccionados se conservan de la última importación. Tus MP y acciones de la app no se
        borran. No se escribe en los Excel originales.
      </div>
      <details className="import-help">
        <summary>Archivos admitidos y preparación</summary>
        <p>
          Guarda y cierra el Excel antes de cargarlo. Conserva sus tablas y encabezados originales;
          las filas nuevas deben estar dentro de la tabla. Si contiene fórmulas, recalcula y guarda
          sus resultados en Excel. Máximo 64 MB por archivo.
        </p>
        <ul>
          {catalog.data?.file_names.map((name) => (
            <li key={name}>{name}</li>
          ))}
        </ul>
      </details>
      {catalog.error && <ErrorBox error={catalog.error} retry={() => void catalog.refetch()} />}
      {error && <ErrorBox error={error} />}
      {(!active || job?.status === 'receiving') && (
        <div className="import-picker">
          <label>
            Elegir Excel actualizados
            <input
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
            <Upload size={17} /> Cargar y revisar
          </button>
        </div>
      )}
      {progress && <p role="status">{progress}</p>}
      {job && (
        <div className="import-review" aria-label="Estado de importación">
          <div
            className={`notice ${job.status === 'failed' ? 'error' : job.status === 'completed' ? 'success' : ''}`}
            role="status"
          >
            {processing && <RefreshCw size={20} className="spin" />}
            <div>
              <strong>{statusLabels[job.status] || job.status}</strong>
              <p>
                {date(job.created_at, true)} · {job.selected_files.join(', ')}
              </p>
              {processing && (
                <p>
                  Puedes seguir consultando la app. Conservamos la versión anterior hasta terminar.
                  Los archivos grandes pueden tardar varios minutos; Allin debe permanecer
                  encendido.
                </p>
              )}
              {job.status === 'receiving' && (
                <p>Para retomar una carga interrumpida, elige de nuevo estos mismos archivos.</p>
              )}
              {job.status === 'completed' && (
                <p>Las consultas ya usan el nuevo Excel y sus cálculos actualizados.</p>
              )}
              {job.error_message && <p>{job.error_message}</p>}
            </div>
          </div>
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
                      <td>{table.source}</td>
                      <td>{number(table.previous_row_count)}</td>
                      <td>{number(table.row_count)}</td>
                      <td>{date(table.last_date)}</td>
                      <td>{date(table.last_valid_date)}</td>
                      <td>{number(table.invalid_rows)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {!!job.report.files?.length && (
            <details className="import-help">
              <summary>Qué archivos se reemplazan y cuáles se conservan</summary>
              <ul>
                {job.report.files.map((file) => (
                  <li key={file.file_name}>
                    {file.file_name} —{' '}
                    {file.origin === 'uploaded'
                      ? 'seleccionado por ti'
                      : `conservado del lote ${job.report.base_batch_key}`}
                  </li>
                ))}
              </ul>
            </details>
          )}
          {!!job.report.errors?.length && (
            <div className="notice error" role="alert">
              <ul>
                {job.report.errors.map((message) => (
                  <li key={message}>{message}</li>
                ))}
              </ul>
            </div>
          )}
          {!!job.report.warnings?.length && (
            <div className="notice" role="alert">
              <ul>
                {job.report.warnings.map((message) => (
                  <li key={message}>{message}</li>
                ))}
              </ul>
            </div>
          )}
          {job.status === 'ready' && (
            <>
              <label className="import-ack">
                <input
                  type="checkbox"
                  checked={acknowledged}
                  onChange={(event) => setAcknowledged(event.target.checked)}
                />
                Confirmo que son bases completas y revisé las fechas, cantidades y advertencias
                anteriores.
              </label>
              <button
                className="button primary"
                disabled={busy || !acknowledged}
                onClick={() => void action('confirmar')}
              >
                Aplicar actualización
              </button>
            </>
          )}
          {job.status === 'receiving' &&
            job.uploaded_files.length === job.selected_files.length && (
              <button
                className="button primary"
                disabled={busy}
                onClick={() => void action('validar')}
              >
                Revisar archivos cargados
              </button>
            )}
          {['receiving', 'queued', 'ready'].includes(job.status) && (
            <button
              className="button secondary"
              disabled={busy}
              onClick={() => void action('descartar')}
            >
              Descartar esta carga
            </button>
          )}
        </div>
      )}
    </section>
  );
}
