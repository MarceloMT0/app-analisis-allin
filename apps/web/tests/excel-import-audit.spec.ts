import { expect, test } from './officeFixture';
import { deferResponse } from './navigationHelpers';

const file = 'BD_Kilometraje_Allin.xlsx';
const job = {
  id: 'import-qa',
  status: 'ready',
  selected_files: [file],
  uploaded_files: [file],
  created_at: '2026-09-03T15:00:00Z',
  report: {},
  error_message: null,
};
const files = { file_names: [file], max_file_bytes: 64 * 1024 * 1024 };

test('Excel locks refresh while a catalog read is in flight', async ({ page }) => {
  const refreshed = deferResponse();
  let holdRefresh = false;
  let refreshReads = 0;
  await page.route('**/preventivos/importaciones/excel', async (route) => {
    if (holdRefresh) {
      refreshReads++;
      await refreshed.promise;
    }
    return route.fulfill({ json: { ...files, jobs: [] } });
  });
  await page.goto('/app/datos/importaciones');
  const refresh = page.getByRole('button', { name: 'Actualizar estado', exact: true });
  await expect(refresh).toBeEnabled();
  holdRefresh = true;
  try {
    await refresh.click();
    await expect.poll(() => refreshReads).toBe(1);
    await expect(refresh).toBeDisabled();
  } finally {
    refreshed.resolve();
  }
  await expect(refresh).toBeEnabled();
});

test('Excel confirmation stays locked until its readback removes the old ready job', async ({
  page,
}) => {
  const refreshed = deferResponse();
  let confirming = false;
  let confirmations = 0;
  let readback = false;
  await page.route('**/preventivos/importaciones/excel', async (route) => {
    if (confirming) {
      readback = true;
      await refreshed.promise;
    }
    return route.fulfill({
      json: {
        ...files,
        jobs: [{ ...job, status: confirming ? 'completed' : 'ready' }],
      },
    });
  });
  await page.route('**/preventivos/importaciones/excel/import-qa/confirmar', (route) => {
    expect(route.request().method()).toBe('POST');
    confirmations++;
    confirming = true;
    return route.fulfill({ status: 202, json: {} });
  });
  await page.goto('/app/datos/importaciones');
  const completeBases = page.getByRole('checkbox', { name: /^Confirmo que son bases completas/ });
  await expect(completeBases).toBeVisible();
  await completeBases.check();
  const apply = page.getByRole('button', { name: 'Aplicar actualización' });
  try {
    await apply.evaluate((button: HTMLButtonElement) => {
      button.click();
      button.click();
    });
    await expect.poll(() => readback).toBe(true);
    await expect(apply).toBeDisabled({ timeout: 1000 });
  } finally {
    refreshed.resolve();
  }
  await expect(page.getByText('Actualización completada', { exact: true })).toBeVisible();
  expect(confirmations).toBe(1);
});

test('Excel confirmation remains locked after a failed readback and can recover with a read', async ({
  page,
}) => {
  let confirmations = 0;
  let recover = false;
  await page.route('**/preventivos/importaciones/excel', (route) => {
    if (confirmations && !recover)
      return route.fulfill({ status: 503, json: { detail: 'No se pudo leer la actualización.' } });
    return route.fulfill({
      json: { ...files, jobs: [{ ...job, status: confirmations ? 'completed' : 'ready' }] },
    });
  });
  await page.route('**/preventivos/importaciones/excel/import-qa/confirmar', (route) => {
    confirmations++;
    return route.fulfill({ status: 202, json: {} });
  });
  await page.goto('/app/datos/importaciones');
  await page.getByRole('checkbox', { name: /^Confirmo que son bases completas/ }).check();
  const apply = page.getByRole('button', { name: 'Aplicar actualización' });
  await apply.click();
  await expect(page.getByText('No se pudo leer la actualización.')).toBeVisible();
  await expect(apply).toBeDisabled();
  recover = true;
  await page.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(page.getByText('Actualización completada', { exact: true })).toBeVisible();
  expect(confirmations).toBe(1);
});

test('an invalid Excel name is rejected before a write or catalog refresh', async ({ page }) => {
  let reads = 0;
  await page.route('**/preventivos/importaciones/excel', (route) => {
    expect(route.request().method()).toBe('GET');
    reads++;
    return route.fulfill({ json: { ...files, jobs: [] } });
  });
  await page.goto('/app/datos/importaciones');
  const input = page.getByLabel('Elegir Excel actualizados');
  await expect(input).toBeEnabled();
  const before = reads;
  await input.setInputFiles({
    name: 'QA.xlsx',
    mimeType: 'application/octet-stream',
    buffer: Buffer.from('SYNTHETIC'),
  });
  await page.getByRole('button', { name: 'Cargar y revisar' }).click();
  await expect(page.getByText(/Selecciona las bases con sus nombres originales/)).toBeVisible();
  expect(reads).toBe(before);
});

test('Excel reports each uploaded file in order and clears the progress after validation', async ({
  page,
}) => {
  const secondFile = 'BD_SalidasERP.xlsx';
  const waiting = [deferResponse(), deferResponse()];
  const uploads: string[] = [];
  const selected = [file, secondFile];
  let validated = false;
  await page.route('**/preventivos/importaciones/excel', (route) => {
    if (route.request().method() === 'POST') {
      expect(route.request().postDataJSON()).toEqual({ selected_files: selected });
      return route.fulfill({
        status: 201,
        json: { ...job, status: 'receiving', selected_files: selected, uploaded_files: [] },
      });
    }
    return route.fulfill({
      json: {
        ...files,
        file_names: selected,
        jobs: validated ? [{ ...job, selected_files: selected, uploaded_files: uploads }] : [],
      },
    });
  });
  await page.route('**/preventivos/importaciones/excel/import-qa/archivos/*', async (route) => {
    expect(route.request().method()).toBe('PUT');
    const hold = waiting[uploads.length];
    const name = new URL(route.request().url()).pathname.split('/').at(-1)!;
    uploads.push(decodeURIComponent(name));
    await hold.promise;
    return route.fulfill({ json: {} });
  });
  await page.route('**/preventivos/importaciones/excel/import-qa/validar', (route) => {
    expect(route.request().method()).toBe('POST');
    expect(uploads).toEqual(selected);
    validated = true;
    return route.fulfill({ json: {} });
  });

  await page.goto('/app/datos/importaciones');
  const input = page.getByLabel('Elegir Excel actualizados');
  await expect(input).toBeEnabled();
  await input.setInputFiles(
    selected.map((name) => ({
      name,
      mimeType: 'application/octet-stream',
      buffer: Buffer.from('SYNTHETIC'),
    })),
  );
  const firstProgress = page.getByText(`Cargando 1 de 2: ${file}`, { exact: true });
  const secondProgress = page.getByText(`Cargando 2 de 2: ${secondFile}`, { exact: true });
  try {
    await page.getByRole('button', { name: 'Cargar y revisar' }).click();
    await expect(firstProgress).toBeVisible();
    await expect.poll(() => uploads).toEqual([file]);
    waiting[0].resolve();
    await expect(secondProgress).toBeVisible();
    expect(validated).toBe(false);
  } finally {
    waiting.forEach(({ resolve }) => resolve());
  }
  await expect(page.getByText('Listo para tu confirmación', { exact: true })).toBeVisible();
  await expect(secondProgress).toHaveCount(0);
});

test('an older Excel report loads by identity and shows published file and site evidence', async ({
  page,
}) => {
  await page.route('**/preventivos/importaciones/excel', (route) =>
    route.fulfill({ json: { ...files, jobs: [] } }),
  );
  await page.route('**/preventivos/importaciones', (route) =>
    route.fulfill({
      json: [{ id: 'qa-batch', batch_key: 'QA-HISTORY', status: 'published', row_count: 4 }],
    }),
  );
  await page.route('**/preventivos/importaciones/excel/archived-qa', (route) =>
    route.fulfill({
      json: {
        ...job,
        id: 'archived-qa',
        status: 'completed',
        completed_at: '2026-09-03T16:00:00Z',
        result_batch_id: 'qa-batch',
        report: {
          sites: {
            column_present: true,
            sites: [{ value: 'qa-site', label: 'Sede QA' }],
            missing_rows: 1,
            unmapped_sites: ['Sede sin depósito'],
          },
        },
      },
    }),
  );
  await page.goto('/app/datos/importaciones?importView=history&importJob=archived-qa');
  const detail = page.getByRole('dialog', { name: 'Detalle de importación' });
  await expect(detail.getByText('Sede QA', { exact: true })).toBeVisible();
  await expect(detail.getByText('Sin depósito asociado: Sede sin depósito')).toBeVisible();
  await expect(detail.getByText('1 filas sin sede')).toBeVisible();
  await expect(detail.getByText('QA-HISTORY', { exact: true })).toBeVisible();
  await detail.getByRole('button', { name: 'Cerrar', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Últimas cargas' })).toBeVisible();
  await expect(page.getByRole('cell', { name: 'Publicado' })).toBeVisible();
});
