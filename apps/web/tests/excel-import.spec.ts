import { openView } from './navigationHelpers';
import { test, expect, type Page } from './officeFixture';
import { Buffer } from 'node:buffer';

const fileName = 'BD_Kilometraje_Allin.xlsx';
async function fixture(
  page: Page,
  failed = false,
  workspace = false,
  initialJob: Record<string, unknown> | null = null,
) {
  let job = initialJob;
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
          base_batch_key: 'QA-BASE',
          files: [
            { file_name: fileName, origin: 'uploaded' },
            { file_name: 'BD_SalidasERP.xlsx', origin: 'inherited' },
          ],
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
  if (workspace) await page.goto('/app/datos/importaciones');
  else {
    await page.goto('/app/preventivos/vehiculos');
    await openView(page, 'Importar archivos');
  }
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

test('Datos reviews replacements and opens a historical report without losing its view', async ({
  page,
}) => {
  const writes = await fixture(page, false, true);
  await expect(page.getByRole('heading', { name: 'Importaciones', level: 1 })).toBeVisible();
  await expect(page.locator('h1')).toHaveCount(1);
  await page.getByLabel('Elegir Excel actualizados').setInputFiles({
    name: fileName,
    mimeType: 'application/octet-stream',
    buffer: Buffer.from('synthetic'),
  });
  await page.getByRole('button', { name: 'Cargar y revisar' }).click();
  await page.getByText('Qué archivos se reemplazan y cuáles se conservan').click();
  await expect(page.getByText('Se reemplaza', { exact: true })).toBeVisible();
  await expect(page.getByText('Se conserva', { exact: true })).toBeVisible();
  await page.getByRole('checkbox').check();
  await page.getByRole('button', { name: 'Aplicar actualización' }).click();
  await expect(page.getByText('Actualización completada', { exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Historial', exact: true }).click();
  await expect(page).toHaveURL(/importView=history/);
  await page.locator('.import-history-table tbody tr').click({ position: { x: 300, y: 20 } });
  const dialog = page.getByRole('dialog', { name: 'Detalle de importación' });
  await expect(dialog.getByRole('table')).toBeVisible();
  await page.reload();
  await expect(page.getByRole('dialog', { name: 'Detalle de importación' })).toBeVisible();
  await page.setViewportSize({ width: 320, height: 900 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.locator('#import-job-upload-qa')).toBeFocused();
  await expect(page.getByRole('heading', { name: 'Últimas cargas' })).toBeVisible();
  await page.getByRole('link', { name: 'Actualizar desde Excel', exact: true }).click();
  await expect(page).toHaveURL(/\/app\/datos\/importaciones$/);
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.goBack();
  await expect(page.getByRole('heading', { name: 'Últimas cargas' })).toBeVisible();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  expect(writes.filter((path) => path.endsWith('/confirmar'))).toHaveLength(1);
});

test('an interrupted upload resumes without creating another job and may be discarded', async ({
  page,
}) => {
  const writes = await fixture(page, false, true, {
    id: 'resume-qa',
    status: 'receiving',
    selected_files: [fileName],
    uploaded_files: [],
    created_at: '2026-09-03T15:00:00Z',
    report: {},
    error_message: null,
  });
  await expect(page.getByText('Para retomar la carga', { exact: false })).toBeVisible();
  await page.reload();
  await page.getByLabel('Elegir Excel actualizados').setInputFiles({
    name: fileName,
    mimeType: 'application/octet-stream',
    buffer: Buffer.from('synthetic'),
  });
  await page.getByRole('button', { name: 'Cargar y revisar' }).click();
  await expect(page.getByText('Listo para tu confirmación', { exact: true })).toBeVisible();
  expect(writes.filter((path) => path === '/preventivos/importaciones/excel')).toHaveLength(0);
  await page.getByRole('button', { name: 'Descartar esta carga' }).click();
  await expect(page.getByText('Importación descartada', { exact: true })).toBeVisible();
  expect(writes.filter((path) => path.endsWith('/confirmar'))).toHaveLength(0);
});

test('processing progresses through polling without a second confirmation', async ({ page }) => {
  const current = {
    id: 'processing-qa',
    status: 'importing',
    selected_files: [fileName],
    uploaded_files: [fileName],
    created_at: '2026-09-03T15:00:00Z',
    report: {},
    error_message: null,
  };
  const writes = await fixture(page, false, true, current);
  await expect(page.getByText('Importando y recalculando', { exact: true })).toBeVisible();
  let reads = 0;
  await page.route('**/preventivos/importaciones/excel', (route) => {
    if (route.request().method() !== 'GET') return route.abort();
    reads++;
    return route.fulfill({
      json: {
        file_names: [fileName],
        max_file_bytes: 64 * 1024 * 1024,
        jobs: [{ ...current, status: reads < 2 ? 'importing' : 'completed' }],
      },
    });
  });
  await expect(page.getByText('Actualización completada', { exact: true })).toBeVisible({
    timeout: 8000,
  });
  expect(reads).toBeGreaterThanOrEqual(2);
  expect(writes).toHaveLength(0);
});

test('a consultation user can read history without upload or confirmation controls', async ({
  page,
}) => {
  await page.route('**/auth/me', (route) =>
    route.fulfill({ json: { enabled: true, role: 'viewer', username: 'consulta' } }),
  );
  const writes = await fixture(page, false, true, {
    id: 'readonly-qa',
    status: 'ready',
    selected_files: [fileName],
    uploaded_files: [fileName],
    created_at: '2026-09-03T15:00:00Z',
    report: {},
    error_message: null,
  });
  await expect(page.getByLabel('Elegir Excel actualizados')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Aplicar actualización' })).toHaveCount(0);
  await page.getByRole('link', { name: 'Historial', exact: true }).click();
  await expect(page.locator('.import-history-table tbody tr')).toHaveCount(1);
  expect(writes).toHaveLength(0);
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
