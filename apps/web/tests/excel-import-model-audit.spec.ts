import { expect, test } from '@playwright/test';
import {
  activeImport,
  completedImport,
  excelImportStep,
  processingImport,
  type ImportCatalog,
  type ImportJob,
} from '../src/ExcelImportContract';
import { checkExcelSelection } from '../src/ExcelImportOperations';

const mileage = 'BD_Kilometraje_Allin.xlsx';
const movements = 'BD_SalidasERP.xlsx';
const stock = 'stock.xlsx';
const catalog: ImportCatalog = {
  file_names: [mileage, movements, stock],
  max_file_bytes: 2,
  jobs: [],
};
const job: ImportJob = {
  id: 'qa',
  status: 'receiving',
  selected_files: [mileage, movements],
  uploaded_files: [],
  created_at: '2026-09-03T15:00:00Z',
  report: {},
  error_message: null,
};
const workbook = (name: string, contents = 'qa') => new File([contents], name);

test('reviewing a workbook selection preserves exact names, maximum size and retry scope', () => {
  const selected = [workbook(movements), workbook(mileage)];
  expect(checkExcelSelection(selected, catalog)).toEqual([movements, mileage]);
  expect(checkExcelSelection(selected, catalog, job)).toEqual([movements, mileage]);
  expect(checkExcelSelection([workbook(movements), workbook(movements)], catalog)).toEqual(
    expect.objectContaining({ message: expect.stringContaining('nombres originales') }),
  );
  expect(checkExcelSelection([workbook('Desconocido.xlsx')], catalog)).toEqual(
    expect.objectContaining({ message: expect.stringContaining('nombres originales') }),
  );
  expect(checkExcelSelection([workbook(mileage, 'largo')], catalog)).toEqual(
    expect.objectContaining({ message: expect.stringContaining('como máximo') }),
  );
  expect(checkExcelSelection([workbook(mileage)], catalog, job)).toEqual(
    expect.objectContaining({ message: expect.stringContaining('los mismos archivos') }),
  );
  expect(checkExcelSelection([workbook(stock), workbook(movements)], catalog, job)).toEqual(
    expect.objectContaining({ message: expect.stringContaining('los mismos archivos') }),
  );
});

test('import progress follows the persisted status and resets for new selections', () => {
  const statuses = [
    [undefined, 0, false, false, false],
    ['receiving', 0, false, true, false],
    ['queued', 1, true, true, false],
    ['validating', 1, true, true, false],
    ['ready', 1, false, true, false],
    ['approved', 2, true, true, false],
    ['importing', 2, true, true, false],
    ['completed', 3, false, false, true],
    ['unchanged', 3, false, false, true],
    ['failed', 1, false, false, false],
    ['cancelled', 1, false, false, false],
  ] as const;
  for (const [status, step, processing, active, completed] of statuses) {
    expect(excelImportStep(status, false)).toBe(step);
    expect(processingImport(status)).toBe(processing);
    expect(activeImport(status)).toBe(active);
    expect(completedImport(status)).toBe(completed);
  }
  expect(excelImportStep('completed', true)).toBe(0);
  expect(excelImportStep('unchanged', true)).toBe(0);
});
