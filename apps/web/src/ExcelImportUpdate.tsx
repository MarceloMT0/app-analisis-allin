import { Check, FileSpreadsheet, Upload } from 'lucide-react';
import { number } from './api';
import {
  activeImport,
  excelImportStep,
  sourceLabels,
  type ImportCatalog,
  type ImportJob,
} from './ExcelImportContract';
import type { useExcelImportOperations } from './ExcelImportOperations';
import { ImportReview } from './ExcelImportReview';

type Operations = ReturnType<typeof useExcelImportOperations>;
type ImportUpdateProps = {
  catalog: ImportCatalog | undefined;
  job: ImportJob | undefined;
  operations: Operations;
  writable: boolean;
  writeLocked: boolean;
  acknowledged: boolean;
  setAcknowledged: (checked: boolean) => void;
};

function ImportSteps({ step }: { step: number }) {
  return (
    <ol className="import-steps" aria-label="Pasos de actualización">
      {['Elegir archivos', 'Revisar contenido', 'Aplicar actualización'].map((label, index) => (
        <li
          key={label}
          className={index < step ? 'done' : index === step ? 'current' : ''}
          aria-current={index === step ? 'step' : undefined}
        >
          <span aria-hidden="true">{index < step ? <Check size={16} /> : index + 1}</span>
          {label}
        </li>
      ))}
    </ol>
  );
}

function ImportFileControls({
  catalog,
  operations,
  writeLocked,
}: Pick<ImportUpdateProps, 'catalog' | 'operations' | 'writeLocked'>) {
  const { files, fileInput, selectFiles, upload } = operations;
  const pickerDisabled = writeLocked || !catalog;
  return (
    <div className="import-picker">
      <label>
        Elegir Excel actualizados
        <input
          ref={fileInput}
          type="file"
          accept=".xlsx"
          multiple
          disabled={pickerDisabled}
          onChange={(event) => selectFiles(Array.from(event.target.files || []))}
        />
      </label>
      <button
        className="button primary"
        disabled={pickerDisabled || !files.length}
        onClick={() => void upload()}
      >
        <Upload size={17} aria-hidden="true" /> Cargar y revisar
      </button>
    </div>
  );
}

function SelectedExcelFiles({ files }: { files: File[] }) {
  if (!files.length) return null;
  return (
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
  );
}

function ImportFileHelp({ fileNames = [] }: { fileNames?: string[] }) {
  return (
    <details className="import-help">
      <summary>Archivos admitidos y preparación</summary>
      <p>
        Guarda y cierra el Excel. Conserva sus tablas y encabezados originales; las filas nuevas
        deben estar dentro de la tabla. Si contiene fórmulas, recalcula y guarda sus resultados
        antes de cargarlo.
      </p>
      <ul className="import-source-list">
        {fileNames.map((name) => (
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
        Tus trabajos, campañas y MP registrados en la app se conservan. No se escribe en los Excel
        originales.
      </p>
    </details>
  );
}

const bytesPerMegabyte = 1024 ** 2;
const fallbackFileLimit = 64 * bytesPerMegabyte;

function ImportFileHeading({ limit }: { limit?: number }) {
  return (
    <div className="import-section-heading">
      <h2>Archivos a actualizar</h2>
      <span>
        .xlsx · hasta {number((limit || fallbackFileLimit) / bytesPerMegabyte)} MB por archivo
      </span>
    </div>
  );
}

function ImportFileAccess({
  writable,
  job,
  ...controls
}: Pick<ImportUpdateProps, 'writable' | 'job' | 'catalog' | 'operations' | 'writeLocked'>) {
  if (!writable)
    return (
      <p className="notice">
        Tu perfil permite consultar el historial. La carga requiere permisos de edición.
      </p>
    );
  if (activeImport(job?.status) && job?.status !== 'receiving') return null;
  return <ImportFileControls {...controls} />;
}

function ImportFilesPanel({
  catalog,
  job,
  operations,
  writable,
  writeLocked,
}: Omit<ImportUpdateProps, 'acknowledged' | 'setAcknowledged'>) {
  const { files, progress } = operations;
  return (
    <section className="import-panel">
      <ImportFileHeading limit={catalog?.max_file_bytes} />
      <p className="import-rule">
        Carga la <strong>base completa</strong> de cada archivo. Los archivos no seleccionados se
        conservan.
      </p>
      <ImportFileAccess
        writable={writable}
        job={job}
        catalog={catalog}
        operations={operations}
        writeLocked={writeLocked}
      />
      <SelectedExcelFiles files={files} />
      {progress && <p role="status">{progress}</p>}
      <ImportFileHelp fileNames={catalog?.file_names} />
    </section>
  );
}

export function ImportUpdate(props: ImportUpdateProps) {
  const { job, operations, writable, writeLocked, acknowledged, setAcknowledged } = props;
  return (
    <>
      <ImportSteps step={excelImportStep(job?.status, operations.files.length > 0)} />
      <ImportFilesPanel {...props} />
      {job && (
        <ImportReview
          job={job}
          writable={writable}
          writeLocked={writeLocked}
          acknowledged={acknowledged}
          setAcknowledged={setAcknowledged}
          action={operations.action}
        />
      )}
    </>
  );
}
