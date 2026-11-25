import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ApiError, appApi } from './api';
import { useDraft } from './NavigationGuard';
import { navigate, useLocation } from './navigation';

export type StockImportJob = {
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
const activeJobs = new Set(['queued', 'validating', 'approved', 'importing']);

function useStockImportQueries(jobId: string | null) {
  const history = useQuery({
    queryKey: ['stock-import-history'],
    queryFn: ({ signal }) => appApi<{ jobs: StockImportJob[] }>(base + '?kind=stock', { signal }),
    refetchOnWindowFocus: false,
  });
  const job = useQuery({
    queryKey: ['stock-import', jobId],
    queryFn: ({ signal }) => appApi<StockImportJob>(`${base}/${jobId}`, { signal }),
    enabled: Boolean(jobId),
    refetchInterval: (query) => (activeJobs.has(query.state.data?.status || '') ? 1500 : false),
    refetchOnWindowFocus: false,
  });
  return { job, history };
}

function useStockMutation() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [uncertain, setUncertain] = useState(false);

  async function action(run: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await run();
    } catch (error) {
      const failure = error instanceof Error ? error : new Error('No se completó la operación.');
      setError(failure);
      if (failure instanceof ApiError && failure.uncertain) setUncertain(true);
    } finally {
      setBusy(false);
    }
  }

  return { action, busy, error, uncertain, setUncertain };
}

function captureInstant(captured: string, timezone: string) {
  // The API validates the chosen zone and its offset together.
  const localTime = captured.length === 16 ? `${captured}:00` : captured;
  return timezone === 'America/Lima' ? `${localTime}-05:00` : `${localTime}Z`;
}

async function createStockJob(captured: string, timezone: string) {
  return appApi<StockImportJob>(base, {
    method: 'POST',
    body: JSON.stringify({
      selected_files: ['stock.xlsx'],
      stock_metadata: {
        captured_at: captureInstant(captured, timezone),
        timezone,
        scope: { kind: 'all', warehouse: '' },
      },
    }),
  });
}

async function reviewFile(jobId: string, file: File) {
  await appApi(`${base}/${jobId}/archivos/stock.xlsx`, { method: 'PUT', body: file });
  await appApi(`${base}/${jobId}/validar`, { method: 'POST' });
}

export function useStockImport() {
  const client = useQueryClient();
  const location = useLocation();
  const jobId = new URL(location, window.location.origin).searchParams.get('stockJob');
  const [file, setFile] = useState<File | null>(null);
  const [captured, setCaptured] = useState('');
  const [timezone, setTimezone] = useState('America/Lima');
  const [warnings, setWarnings] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const { action, busy, error, uncertain, setUncertain } = useStockMutation();
  const release = useDraft(Boolean(!jobId && (file || captured)));
  const { job, history } = useStockImportQueries(jobId);

  useEffect(() => {
    setWarnings(false);
    setConfirmed(false);
  }, [jobId]);

  function select(id: string) {
    release();
    setUncertain(false);
    navigate('/app/datos/importaciones?tipo=stock&stockJob=' + id, false);
  }

  async function upload() {
    if (!file || !captured) return;
    const created = await createStockJob(captured, timezone);
    select(created.id);
    await reviewFile(created.id, file);
    await client.invalidateQueries({ queryKey: ['stock-import', created.id] });
    setFile(null);
    await history.refetch();
  }

  function recover() {
    if (jobId) void job.refetch();
    void history.refetch();
  }

  return {
    file,
    setFile,
    captured,
    setCaptured,
    timezone,
    setTimezone,
    warnings,
    setWarnings,
    confirmed,
    setConfirmed,
    job,
    history,
    jobId,
    busy,
    error,
    uncertain,
    recover,
    select,
    upload: () => void action(upload),
    resume: () =>
      void action(async () => {
        if (!jobId || !file) return;
        await reviewFile(jobId, file);
        await job.refetch();
      }),
    confirm: () =>
      void action(async () => {
        await appApi(`${base}/${jobId}/confirmar`, {
          method: 'POST',
          body: JSON.stringify({ capture_confirmed: true, accept_warnings: warnings }),
        });
        await job.refetch();
      }),
    discard: () =>
      void action(async () => {
        await appApi(`${base}/${jobId}/descartar`, { method: 'POST' });
        await job.refetch();
      }),
  };
}
