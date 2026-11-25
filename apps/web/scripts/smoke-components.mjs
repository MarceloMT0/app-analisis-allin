import { openView } from './smoke-navigation.mjs';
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
  // The current Maestro corrected this code's old engine/gearbox mismatch.
  expect(detail.item.imported_component).toBe('ACEITE CAJA');
  expect(detail.item.status).toBe('correct');
  expect(detail.erp_descriptions.length).toBeGreaterThan(0);
  expect(detail.erp_descriptions[0].description).toContain('ACEITE');
  expect(
    detail.item.plan_usages.some(({ activity }) => activity === 'CAMBIAR ACEITE DE CAJA'),
  ).toBe(true);

  await page.goto('http://127.0.0.1:8002/app/catalogo/componentes');
  await expect(
    page.getByRole('heading', { name: 'Componentes', exact: true, level: 1 }),
  ).toBeVisible();
  await openView(page, 'Mantenimiento', 'Planes preventivos');
  await expect(page.getByRole('heading', { name: 'Cómo avanza el plan' })).toBeVisible();
  await expect(page.getByText('15,000 km').first()).toBeVisible();
  await page.screenshot({ path: 'test-results/local-family-plan.png', fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/local-family-plan-mobile.png', fullPage: true });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await openView(page, 'Catálogo', 'Códigos ERP');
  await page.getByLabel('Buscar componente por código o descripción ERP').fill('2801.0011.N');
  await expect(page.getByText('2801.0011.N', { exact: true })).toBeVisible({ timeout: 30_000 });
  await page.screenshot({ path: 'test-results/local-components-catalog.png' });
  const codeRow = page.getByRole('row', { name: /2801\.0011\.N/ });
  await expect(codeRow.getByRole('cell', { name: 'ACEITE CAJA', exact: true })).toBeVisible();
  await codeRow.getByRole('button', { name: 'Revisar código 2801.0011.N', exact: true }).click();
  await expect(page).toHaveURL(/\/app\/catalogo\/codigos\/2801\.0011\.N(?:\?|$)/);
  const description = detail.item.erp_description || detail.erp_descriptions[0].description;
  await expect(
    page.getByRole('heading', { name: description, exact: true, level: 1 }),
  ).toBeVisible();
  await expect(
    page
      .getByRole('region', { name: 'Clasificación del código' })
      .getByRole('button', { name: 'Componente controlado', exact: true }),
  ).toHaveText('ACEITE CAJA');
  await page.screenshot({ path: 'test-results/local-component-detail.png' });
  await page.getByRole('button', { name: 'Volver a la consulta', exact: true }).click();

  const groupedResponse = await page.request.get(
    'http://127.0.0.1:8002/preventivos/componentes/agrupados?query=ACEITE%20MOTOR',
    { maxRetries: 1 },
  );
  expect(groupedResponse.ok()).toBeTruthy();
  const grouped = await groupedResponse.json();
  expect(grouped.items.some((value) => value.component === 'ACEITE MOTOR')).toBeTruthy();
  await openView(page, 'Catálogo', 'Componentes');
  await page.getByLabel('Buscar componente controlado o código').fill('ACEITE MOTOR');
  await page.getByRole('button', { name: 'Abrir componente ACEITE MOTOR', exact: true }).click();
  const componentPage = page.getByRole('region', { name: 'ACEITE MOTOR', exact: true });
  await expect(
    componentPage.getByRole('heading', { name: 'ACEITE MOTOR', exact: true, level: 1 }),
  ).toBeVisible();
  await expect(
    componentPage.getByRole('tab', { name: 'Productos y uso', exact: true }),
  ).toBeVisible();
  await expect(componentPage.getByRole('button', { name: 'Código', exact: true })).toBeVisible();
  await componentPage.getByRole('tab', { name: 'Frecuencias', exact: true }).click();
  await expect(
    componentPage.getByRole('heading', { name: 'Frecuencia general', exact: true }),
  ).toBeVisible();
  await componentPage.getByRole('tab', { name: 'Control de salidas', exact: true }).click();
  await expect(
    componentPage.getByRole('heading', { name: 'Salidas repetidas', exact: true }),
  ).toBeVisible();
  await componentPage.getByRole('tab', { name: 'Productos y uso', exact: true }).click();
  await page.screenshot({ path: 'test-results/local-controlled-component-detail.png' });

  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/local-component-detail-mobile.png' });
  const target = '0109.0002.N';
  const codeResponse = await page.request.get(
    `http://127.0.0.1:8002/preventivos/componentes/${target}`,
  );
  expect(codeResponse.ok()).toBeTruthy();
  const code = (await codeResponse.json()).item;
  const tile = componentPage
    .getByRole('region', { name: 'En este componente', exact: true })
    .locator(`[data-code="${target}"]`);
  await expect(tile).toBeVisible();
  const activity = tile.getByRole('checkbox', { name: `En uso: ${target}`, exact: true });
  if (code.is_active === false) {
    await expect(activity).not.toBeChecked();
    await expect(tile.getByText('Fuera de uso', { exact: true })).toBeVisible();
  } else await expect(activity).toBeChecked();
  expect(await componentPage.evaluate((e) => e.scrollWidth <= e.clientWidth + 1)).toBe(true);
  await page.screenshot({ path: 'test-results/local-code-activity-mobile.png' });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.screenshot({ path: 'test-results/local-code-activity.png' });
  expect(errors).toEqual([]);
  console.log('Components live: real catalog, detail and read-only desktop/mobile display passed.');
} finally {
  await browser.close();
}
