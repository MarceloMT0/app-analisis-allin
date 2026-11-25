import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { FileSpreadsheet, History, RefreshCw, Upload } from 'lucide-react';
import { api, type Batch } from './api';
import type { MouseEvent, ReactNode } from 'react';
import { Empty, ErrorBox } from './ui';
import { navigate, useLocation } from './navigation';
import { canWrite } from './session';
import './styles/excel-import.css';

import { processingImport, type ImportCatalog, type ImportJob } from './ExcelImportContract';
import { ImportUpdate } from './ExcelImportUpdate';
import { ImportHistory, ImportJobDetail } from './ExcelImportHistory';
import { useExcelImportOperations } from './ExcelImportOperations';

type CatalogRead = ReturnType<typeof useExcelImportReads>['catalog'];
type BatchesRead = ReturnType<typeof useExcelImportReads>['batches'];

function useExcelImportAddress(workspace: boolean) {
  const location = useLocation();
  const params = new URLSearchParams(location.split('?')[1]);
  const history = workspace && params.get('importView') === 'history';
  const selected = workspace ? params.get('importJob') : null;
  function update(values: Record<string, string | null>) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(values)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    navigate(window.location.pathname + (next.size ? `?${next}` : ''), false);
  }
  return { history, selected, update };
}

function useExcelImportReads(history: boolean) {
  const catalog = useQuery({
    queryKey: ['excel-imports'],
    queryFn: ({ signal }) => api<ImportCatalog>('/importaciones/excel', { signal }),
    refetchInterval: (query) =>
      processingImport(query.state.data?.jobs[0]?.status) ? 2000 : false,
    refetchOnWindowFocus: false,
  });
  const batches = useQuery({
    queryKey: ['batches'],
    queryFn: ({ signal }) => api<Batch[]>('/importaciones', { signal }),
    enabled: history,
  });
  const job = catalog.data?.jobs[0];
  return { catalog, batches, job };
}

function useImportDetail(catalog: CatalogRead, batches: BatchesRead, selected: string | null) {
  const knownJob = catalog.data?.jobs.find((item) => item.id === selected);
  const detail = useQuery({
    queryKey: ['excel-import-detail', selected],
    queryFn: ({ signal }) =>
      api<ImportJob>(`/importaciones/excel/${encodeURIComponent(selected!)}`, { signal }),
    enabled: !!selected && !knownJob && !catalog.isPending,
  });
  const selectedJob = knownJob || detail.data;
  const selectedBatch = batches.data?.find((batch) => batch.id === selectedJob?.result_batch_id);
  return { detail, selectedJob, selectedBatch };
}

function useImportConfirmation(job: ImportJob | undefined) {
  const client = useQueryClient();
  const [acknowledged, setAcknowledged] = useState(false);
  useEffect(() => {
    setAcknowledged(false);
    if (job?.status === 'completed') {
      void client.invalidateQueries({ queryKey: ['panel'] });
      void client.invalidateQueries({ queryKey: ['batches'] });
      void client.invalidateQueries({ queryKey: ['alerts'] });
    }
  }, [job?.id, job?.status, client]);

  return { acknowledged, setAcknowledged };
}

function ImportHeader({
  workspace,
  refreshing,
  onRefresh,
}: {
  workspace: boolean;
  refreshing: boolean;
  onRefresh: () => void;
}) {
  const Heading = workspace ? 'h1' : 'h2';
  return (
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
        <button className="button secondary" disabled={refreshing} onClick={onRefresh}>
          <RefreshCw size={18} aria-hidden="true" /> Actualizar estado
        </button>
      )}
    </header>
  );
}

function ImportTab({
  history,
  selected,
  onSelect,
  children,
}: {
  history: boolean;
  selected: boolean;
  onSelect: (value: string | null) => void;
  children: ReactNode;
}) {
  function select(event: MouseEvent<HTMLAnchorElement>) {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    onSelect(history ? 'history' : null);
  }
  return (
    <a
      href={history ? '?importView=history' : '?importView=update'}
      aria-current={selected ? 'page' : undefined}
      onClick={select}
    >
      {children}
    </a>
  );
}

function ImportNavigation({
  history,
  onSelect,
}: {
  history: boolean;
  onSelect: (value: string | null) => void;
}) {
  return (
    <nav className="import-navigation" aria-label="Vistas de importaciones">
      <ImportTab history={false} selected={!history} onSelect={onSelect}>
        <Upload size={18} aria-hidden="true" /> Actualizar desde Excel
      </ImportTab>
      <ImportTab history selected={history} onSelect={onSelect}>
        <History size={18} aria-hidden="true" /> Historial
      </ImportTab>
    </nav>
  );
}

function ImportFeedback({
  catalog,
  operationError,
}: {
  catalog: CatalogRead;
  operationError: Error | null;
}) {
  return (
    <>
      {catalog.error && <ErrorBox error={catalog.error} retry={() => void catalog.refetch()} />}
      {operationError && <ErrorBox error={operationError} />}
      {catalog.isPending && <Empty title="Cargando importaciones…" />}
    </>
  );
}

export function ExcelImport({ workspace = false }: { workspace?: boolean }) {
  const { history, selected, update } = useExcelImportAddress(workspace);
  const { catalog, batches, job } = useExcelImportReads(history);
  const details = useImportDetail(catalog, batches, selected);
  const confirmation = useImportConfirmation(job);
  const writable = canWrite();
  const operations = useExcelImportOperations({
    data: catalog.data,
    job,
    writable: writable && !catalog.error,
    refresh: catalog.refetch,
  });
  function refresh() {
    void catalog.refetch();
    if (history) void batches.refetch();
  }
  return (
    <section
      className={`excel-import ${workspace ? 'import-workspace' : ''}`}
      aria-labelledby="excel-import-title"
    >
      <ImportHeader
        workspace={workspace}
        refreshing={operations.busy || catalog.isFetching}
        onRefresh={refresh}
      />
      {workspace && (
        <ImportNavigation
          history={history}
          onSelect={(view) => update({ importView: view, importJob: null })}
        />
      )}
      <ImportFeedback catalog={catalog} operationError={operations.error} />
      {history ? (
        <ImportHistory
          catalog={catalog}
          batches={batches}
          onOpen={(id) => update({ importJob: id })}
        />
      ) : (
        <ImportUpdate
          catalog={catalog.data}
          job={job}
          operations={operations}
          writable={writable}
          writeLocked={operations.busy || Boolean(catalog.error)}
          {...confirmation}
        />
      )}
      {selected && (
        <ImportJobDetail
          selected={selected}
          {...details}
          onClose={() => update({ importJob: null })}
        />
      )}
    </section>
  );
}
