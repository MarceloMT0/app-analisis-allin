import type { UseQueryResult } from '@tanstack/react-query';
import { ChevronRight } from 'lucide-react';
import { date, number, type Batch } from './api';
import {
  sourceLabels,
  statusLabels,
  type ImportCatalog,
  type ImportJob,
} from './ExcelImportContract';
import { ImportReport } from './ExcelImportReport';
import { Empty, ErrorBox, Modal } from './ui';

type Read<T> = UseQueryResult<T, Error>;

function ImportJobHistoryRow({ item, onOpen }: { item: ImportJob; onOpen: (id: string) => void }) {
  const created = date(item.created_at, true);
  return (
    <tr onClick={() => onOpen(item.id)}>
      <td>
        <button
          id={`import-job-${item.id}`}
          className="import-row-link"
          onClick={(event) => {
            event.stopPropagation();
            onOpen(item.id);
          }}
          aria-label={`Abrir importación del ${created}`}
        >
          {created}
        </button>
      </td>
      <td>{item.selected_files.map((name) => sourceLabels[name] || name).join(' · ')}</td>
      <td>
        <span className={`import-status import-status-${item.status}`}>
          {statusLabels[item.status] || item.status}
        </span>
      </td>
      <td>
        <ChevronRight size={18} aria-hidden="true" />
      </td>
    </tr>
  );
}

function ImportJobHistory({
  catalog,
  onOpen,
}: {
  catalog: Read<ImportCatalog>;
  onOpen: (id: string) => void;
}) {
  const jobs = catalog.data?.jobs;
  return (
    <section className="import-panel">
      <div className="import-section-heading">
        <h2>Últimas cargas</h2>
        <span>Hasta 20 cargas recientes</span>
      </div>
      {catalog.isSuccess && !jobs?.length && <Empty title="No hay cargas registradas" />}
      {Boolean(jobs?.length) && (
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
              {jobs?.map((item) => (
                <ImportJobHistoryRow key={item.id} item={item} onOpen={onOpen} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function ImportBatchHistory({ batches }: { batches: Read<Batch[]> }) {
  return (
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
  );
}

export function ImportHistory({
  catalog,
  batches,
  onOpen,
}: {
  catalog: Read<ImportCatalog>;
  batches: Read<Batch[]>;
  onOpen: (id: string) => void;
}) {
  return (
    <>
      <ImportJobHistory catalog={catalog} onOpen={onOpen} />
      <ImportBatchHistory batches={batches} />
    </>
  );
}

type ImportDetails = {
  selected: string;
  selectedJob: ImportJob | undefined;
  selectedBatch: Batch | undefined;
  detail: Read<ImportJob>;
  onClose: () => void;
};

function ImportJobDetailContent({
  selectedJob,
  selectedBatch,
  detail,
}: Omit<ImportDetails, 'selected' | 'onClose'>) {
  if (!selectedJob) {
    if (detail.error) return <ErrorBox error={detail.error} retry={() => void detail.refetch()} />;
    return <Empty title="Cargando revisión…" />;
  }
  return (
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
      {selectedJob.error_message && <p className="notice error">{selectedJob.error_message}</p>}
      <ImportReport job={selectedJob} />
      {selectedJob.completed_at && <p>Finalizada: {date(selectedJob.completed_at, true)}</p>}
      {selectedBatch && (
        <p>
          Lote publicado: <strong>{selectedBatch.batch_key}</strong>
        </p>
      )}
    </div>
  );
}

export function ImportJobDetail({ selected, onClose, ...detail }: ImportDetails) {
  const { selectedJob } = detail;
  return (
    <Modal
      title="Detalle de importación"
      description={selectedJob ? date(selectedJob.created_at, true) : 'Revisión de la carga'}
      open
      onClose={onClose}
      closeOnOutside
      returnFocusId={`import-job-${selected}`}
      wide
      className="import-detail-modal"
    >
      <ImportJobDetailContent {...detail} />
    </Modal>
  );
}
