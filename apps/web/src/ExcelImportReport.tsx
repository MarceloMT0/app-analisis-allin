import { date, number } from './api';
import { sourceLabels, tableLabels, type ImportJob } from './ExcelImportContract';

type Report = ImportJob['report'];

function ImportTableReport({ tables }: Pick<Report, 'tables'>) {
  if (!tables?.length) return null;
  return (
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
          {tables.map((table) => (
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
  );
}

function ImportFileReport({ files, base_batch_key }: Pick<Report, 'files' | 'base_batch_key'>) {
  if (!files?.length) return null;
  return (
    <details className="import-help">
      <summary>Qué archivos se reemplazan y cuáles se conservan</summary>
      <ul className="import-source-list">
        {files.map((file) => (
          <li key={file.file_name}>
            <div>
              <strong>{sourceLabels[file.file_name] || file.file_name}</strong>
              <small>{file.file_name}</small>
            </div>
            <span className={`import-origin ${file.origin === 'uploaded' ? 'replacement' : ''}`}>
              {file.origin === 'uploaded' ? 'Se reemplaza' : 'Se conserva'}
            </span>
          </li>
        ))}
      </ul>
      {base_batch_key && <p>Lote de origen: {base_batch_key}</p>}
    </details>
  );
}

function ImportSiteReport({ sites }: Pick<Report, 'sites'>) {
  if (!sites) return null;
  return (
    <section className="notice">
      <strong>Sedes de las salidas</strong>
      <p>
        {sites.column_present
          ? sites.sites.map((s) => s.label).join(' · ')
          : 'Columna Sede ausente; se conservarán como Sin sede'}
      </p>
      <small>{number(sites.missing_rows)} filas sin sede</small>
      {!!sites.unmapped_sites.length && (
        <p>Sin depósito asociado: {sites.unmapped_sites.join(', ')}</p>
      )}
    </section>
  );
}

function ImportMessages({
  messages,
  title,
  error = false,
}: {
  messages?: string[];
  title: string;
  error?: boolean;
}) {
  if (!messages?.length) return null;
  return (
    <div className={error ? 'notice error' : 'notice'} role="alert">
      <strong>{title}</strong>
      <ul>
        {messages.map((message) => (
          <li key={message}>{message}</li>
        ))}
      </ul>
    </div>
  );
}

export function ImportReport({ job }: { job: ImportJob }) {
  const { tables, files, base_batch_key, sites, errors, warnings } = job.report;
  return (
    <div className="import-report">
      <ImportTableReport tables={tables} />
      <ImportFileReport files={files} base_batch_key={base_batch_key} />
      <ImportSiteReport sites={sites} />
      <ImportMessages messages={errors} title="Errores que impiden aplicar" error />
      <ImportMessages messages={warnings} title="Revisa antes de aplicar" />
    </div>
  );
}
