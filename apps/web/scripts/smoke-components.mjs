import { chromium, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

// Live display check only. Component corrections and imported sources stay unchanged.
await mkdir('test-results', { recursive: true });
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.route('**/*', (route) =>
    ['GET', 'HEAD'].includes(route.request().method()) ? route.continue() : route.abort(),
  );
  const response = await page.request.get(
    'http://127.0.0.1:8002/preventivos/componentes/2801.0011.N',
  );
  expect(response.ok()).toBeTruthy();
  const detail = await response.json();
  expect(detail.item.imported_component).toBe('ACEITE MOTOR');
  expect(detail.item.status).toBe('pending');
  expect(detail.erp_descriptions.length).toBeGreaterThan(0);
  expect(detail.erp_descriptions[0].description).toContain('ACEITE');
  const noMovementResponse = await page.request.get(
    'http://127.0.0.1:8002/preventivos/componentes/0101.0001.N',
  );
  expect(noMovementResponse.ok()).toBeTruthy();
  const noMovementDetail = await noMovementResponse.json();
  expect(noMovementDetail.item.erp_name).toBe('NO TOCAR');
  expect(noMovementDetail.erp_descriptions).toEqual([]);

  await page.goto('http://127.0.0.1:8002/app/componentes/controlados');
  await expect(
    page.getByRole('heading', { name: 'Componentes controlados', exact: true, level: 2 }),
  ).toBeVisible();
  await page.getByRole('link', { name: 'Planes por familia', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Cómo avanza el plan' })).toBeVisible();
  await expect(page.getByText('15,000 km').first()).toBeVisible();
  await page.screenshot({ path: 'test-results/local-family-plan.png', fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/local-family-plan-mobile.png', fullPage: true });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.getByRole('link', { name: 'Códigos ERP', exact: true }).click();
  await page.getByLabel('Buscar componente por código o descripción ERP').fill('2801.0011.N');
  await expect(page.getByText('2801.0011.N', { exact: true })).toBeVisible({ timeout: 30_000 });
  await page.screenshot({ path: 'test-results/local-components-catalog.png' });
  await page
    .getByRole('row', { name: /2801\.0011\.N/ })
    .getByRole('cell', { name: 'ACEITE MOTOR' })
    .click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText('Descripción en salidas ERP')).toBeVisible();
  await expect(
    dialog.getByText(detail.erp_descriptions[0].description, { exact: true }),
  ).toBeVisible();
  await expect(dialog.getByText('ACEITE MOTOR', { exact: true }).first()).toBeVisible();
  await expect(dialog.getByText('CAMBIAR ACEITE DE CAJA', { exact: true }).first()).toBeVisible();
  await page.screenshot({ path: 'test-results/local-component-detail.png' });
  await dialog.getByRole('button', { name: 'Cerrar' }).click();

  const groupedResponse = await page.request.get(
    'http://127.0.0.1:8002/preventivos/componentes/agrupados?query=ACEITE%20MOTOR',
  );
  expect(groupedResponse.ok()).toBeTruthy();
  const grouped = await groupedResponse.json();
  expect(grouped.items.some((value) => value.component === 'ACEITE MOTOR')).toBeTruthy();
  await page.getByRole('link', { name: 'Componentes controlados', exact: true }).click();
  await page.getByLabel('Buscar componente controlado o código').fill('ACEITE MOTOR');
  await page
    .getByRole('row', { name: /ACEITE MOTOR/ })
    .getByRole('cell', { name: 'SISTEMAS GENERALES' })
    .click();
  const groupedDialog = page.getByRole('dialog');
  await expect(groupedDialog.getByRole('heading', { name: 'ACEITE MOTOR' })).toBeVisible();
  await expect(groupedDialog.getByLabel('Nombre')).toBeVisible();
  await expect(groupedDialog.getByLabel('Código ERP para agregar')).toBeVisible();
  await page.screenshot({ path: 'test-results/local-controlled-component-detail.png' });

  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/local-component-detail-mobile.png' });
  expect(errors).toEqual([]);
  console.log('Components live: real catalog, detail and read-only desktop/mobile display passed.');
} finally {
  await browser.close();
}
