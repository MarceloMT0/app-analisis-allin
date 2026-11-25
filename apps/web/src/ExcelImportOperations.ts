import { useRef, useState } from 'react';
import { api } from './api';
import type { ImportCatalog, ImportJob } from './ExcelImportContract';

const base = '/importaciones/excel';
export type ExcelImportAction = 'confirmar' | 'descartar' | 'validar';

export function checkExcelSelection(files: File[], catalog: ImportCatalog, receiving?: ImportJob) {
  const names = files.map((file) => file.name);
  if (
    new Set(names).size !== names.length ||
    names.some((name) => !catalog.file_names.includes(name))
  ) {
    return new Error(
      'Selecciona las bases con sus nombres originales. Consulta la lista de archivos admitidos.',
    );
  }
  if (files.some((file) => file.size > catalog.max_file_bytes))
    return new Error('Cada Excel puede pesar como máximo 64 MB.');
  const expected = receiving?.selected_files;
  if (
    expected &&
    (names.length !== expected.length || names.some((name) => !expected.includes(name)))
  )
    return new Error(
      'Para continuar, selecciona los mismos archivos indicados abajo. O descarta esta carga y comienza otra.',
    );
  return names;
}

async function openReview(names: string[]) {
  return api<ImportJob>(base, {
    method: 'POST',
    body: JSON.stringify({ selected_files: names }),
  });
}

async function uploadSelectedFiles(id: string, files: File[], onProgress: (value: string) => void) {
  for (const [index, file] of files.entries()) {
    onProgress(`Cargando ${index + 1} de ${files.length}: ${file.name}`);
    await api(`${base}/${id}/archivos/${encodeURIComponent(file.name)}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/octet-stream' },
      body: file,
      signal: AbortSignal.timeout(120_000),
    });
  }
  await api(`${base}/${id}/validar`, { method: 'POST' });
}

function excelAction(id: string, name: ExcelImportAction, acknowledged: boolean) {
  const confirmation =
    name === 'confirmar'
      ? JSON.stringify({ complete_sources: acknowledged, accept_warnings: acknowledged })
      : undefined;
  return api(`${base}/${id}/${name}`, { method: 'POST', body: confirmation });
}

function useExcelMutation(refresh: () => Promise<unknown>) {
  const running = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [progress, setProgress] = useState('');
  async function run(operation: () => Promise<unknown>, failure: string) {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    setError(null);
    try {
      await operation();
    } catch (cause) {
      setError(cause instanceof Error ? cause : new Error(failure));
    } finally {
      try {
        await refresh();
      } finally {
        running.current = false;
        setBusy(false);
        setProgress('');
      }
    }
  }
  return { busy, error, progress, setError, setProgress, run };
}

function useExcelUpload({
  data,
  job,
  available,
  mutation,
}: {
  data: ImportCatalog | undefined;
  job: ImportJob | undefined;
  available: boolean;
  mutation: ReturnType<typeof useExcelMutation>;
}) {
  const [files, setFiles] = useState<File[]>([]);
  const fileInput = useRef<HTMLInputElement>(null);

  function selectFiles(value: File[]) {
    setFiles(value);
    mutation.setError(null);
  }

  async function upload() {
    if (!available || !data || !files.length) return;
    const receiving = job?.status === 'receiving' ? job : undefined;
    const checked = checkExcelSelection(files, data, receiving);
    if (checked instanceof Error) {
      mutation.setError(checked);
      return;
    }
    await mutation.run(async () => {
      const selected = receiving ?? (await openReview(checked));
      await uploadSelectedFiles(selected.id, files, mutation.setProgress);
      setFiles([]);
      if (fileInput.current) fileInput.current.value = '';
    }, 'No se pudo cargar el archivo.');
  }
  return { files, fileInput, selectFiles, upload };
}

export function useExcelImportOperations({
  data,
  job,
  writable,
  refresh,
}: {
  data: ImportCatalog | undefined;
  job: ImportJob | undefined;
  writable: boolean;
  refresh: () => Promise<unknown>;
}) {
  const mutation = useExcelMutation(refresh);
  const available = writable && !mutation.busy;
  const upload = useExcelUpload({ data, job, available, mutation });
  async function action(name: ExcelImportAction, acknowledged: boolean) {
    if (!job || !available) return;
    await mutation.run(
      () => excelAction(job.id, name, acknowledged),
      'No se pudo completar la solicitud.',
    );
  }

  return {
    ...upload,
    busy: mutation.busy,
    progress: mutation.progress,
    error: mutation.error,
    action,
  };
}
