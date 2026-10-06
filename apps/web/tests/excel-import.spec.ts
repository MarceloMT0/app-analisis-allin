import { openView } from './navigationHelpers';
import { test, expect, type Page } from '@playwright/test';
import { Buffer } from 'node:buffer';

const fileName = 'BD_Kilometraje_Allin.xlsx';
async function fixture(page: Page, failed = false) {
  let job: Record<string, unknown> | null = null;
  const writes: string[] = [];
  await page.route('**/preventivos/**', async (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const path = new URL(route.request().url()).pathname;
    const method = route.request().method();
    if (path === '/preventivos/panel')
      return route.fulfill({
        json: {
          items: [],
          total: 0,
          fleet_total: 309,
          alert_total: 77,
          families: [],
          states: [],
          offset: 0,
          limit: 25,
          batch_key: 'QA',
          calculated_at: '2026-09-03T15:00:00Z',
          calculation_id: 'QA',
          pending_jobs: 0,
          running_jobs: 0,
          latest_job_status: null,
        },
      });
    if (path === '/preventivos/importaciones') return route.fulfill({ json: [] });
    if (path === '/preventivos/importaciones/excel' && method === 'GET')
      return route.fulfill({
        json: {
          file_names: [fileName, 'BD_SalidasERP.xlsx'],
          max_file_bytes: 64 * 1024 * 1024,
          jobs: job ? [job] : [],
        },
      });
    if (method !== 'GET') {
      writes.push(path);
      if (path === '/preventivos/importaciones/excel') {
        job = {
          id: 'upload-qa',
          status: 'receiving',
          selected_files: [fileName],
          uploaded_files: [],
          created_at: '2026-09-03T15:00:00Z',
          report: {},
          error_message: null,
        };
      } else if (path.includes('/archivos/')) {
        job!.uploaded_files = [fileName];
      } else if (path.endsWith('/validar')) {
        job!.status = failed ? 'failed' : 'ready';
        job!.report = {
          tables: [
            {
              source: 'Kilometraje',
              row_count: 50,
              previous_row_count: 100,
              last_date: '2026-09-02',
              last_valid_date: failed ? null : '2026-09-02',
              invalid_rows: failed ? 5 : 0,
            },
          ],
          errors: failed
            ? ['Kilometraje: 5 filas incompletas. Revisar filas de Excel: 2, 3, 4.']
            : [],
          warnings: [
            'Kilometraje: disminuye de 100 a 50 filas. Comprueba que sea la base completa.',
          ],
        };
      } else if (path.endsWith('/confirmar')) {
        expect(route.request().postDataJSON()).toEqual({
          complete_sources: true,
          accept_warnings: true,
        });
        job!.status = 'completed';
      } else if (path.endsWith('/descartar')) job!.status = 'cancelled';
      else return route.fulfill({ status: 404, json: { detail: 'Unexpected mock request' } });
      return route.fulfill({
        status: method === 'POST' && path.endsWith('/excel') ? 201 : 200,
        json: job,
      });
    }
    return route.fulfill({ status: 404, json: { detail: 'Unexpected mock request' } });
  });
  await page.goto('/');
  await page.getByRole('link', { name: 'Preventivos', exact: true }).click();
  await openView(page, 'Importar archivos');
  return writes;
}

test('upload, review warnings, confirm once and complete without manual commands', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.getByLabel('Elegir Excel actualizados').setInputFiles({
    name: fileName,
    mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    buffer: Buffer.from('synthetic upload; API is mocked'),
  });
  await page.getByRole('button', { name: 'Cargar y revisar' }).click();
  await expect(page.getByText('Listo para tu confirmación', { exact: true })).toBeVisible();
  const apply = page.getByRole('button', { name: 'Aplicar actualización' });
  await expect(apply).toBeDisabled();
  await expect(page.getByText('Kilometraje: disminuye')).toBeVisible();
  await page.getByRole('checkbox').check();
  await apply.click();
  await expect(page.getByText('Actualización completada', { exact: true })).toBeVisible();
  expect(writes.filter((path) => path.endsWith('/confirmar'))).toHaveLength(1);
});

test('invalid Excel cannot be applied and stays usable on mobile', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const writes = await fixture(page, true);
  await page.getByLabel('Elegir Excel actualizados').setInputFiles({
    name: fileName,
    mimeType: 'application/octet-stream',
    buffer: Buffer.from('synthetic'),
  });
  await page.getByRole('button', { name: 'Cargar y revisar' }).click();
  await expect(page.getByText('No se aplicó la importación', { exact: true })).toBeVisible();
  await expect(page.getByText('Kilometraje: 5 filas incompletas.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Aplicar actualización' })).toHaveCount(0);
  expect(writes.filter((path) => path.endsWith('/confirmar'))).toHaveLength(0);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
  ).toBeTruthy();
});

test('unknown workbook is rejected without starting an import', async ({ page }) => {
  const writes = await fixture(page);
  await page.getByLabel('Elegir Excel actualizados').setInputFiles({
    name: 'desconocido.xlsx',
    mimeType: 'application/octet-stream',
    buffer: Buffer.from('synthetic'),
  });
  await page.getByRole('button', { name: 'Cargar y revisar' }).click();
  await expect(
    page.getByText('Selecciona las bases con sus nombres originales.', { exact: false }),
  ).toBeVisible();
  expect(writes).toHaveLength(0);
});
