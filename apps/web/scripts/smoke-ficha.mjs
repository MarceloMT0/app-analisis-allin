import { openView } from './smoke-navigation.mjs';
import { chromium, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

// Live display check only. The browser rejects every write method.
await mkdir('test-results', { recursive: true });
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.route('**/*', (route) =>
    ['GET', 'HEAD'].includes(route.request().method()) ? route.continue() : route.abort(),
  );

  const response = await page.request.get('http://127.0.0.1:8002/ficha/padrones/2004');
  expect(response.ok()).toBeTruthy();
  const detail = await response.json();
  expect(detail.component_sheet.components.length).toBeGreaterThan(0);

  await page.goto('http://127.0.0.1:8002/app/flota/vehiculos?lista=1');
  await page.getByLabel('Buscar ficha por padrón exacto').fill('2004');
  await page.getByRole('button', { name: 'Abrir ficha 2004', exact: true }).click();

  await expect(page.getByRole('heading', { name: 'Padrón 2004' })).toBeVisible();
  const motor = page.getByRole('button', { name: 'Abrir sistema MOTOR', exact: true });
  await expect(motor).toBeVisible();
  await page.screenshot({ path: 'test-results/local-ficha-systems.png', fullPage: true });

  await motor.click();
  await page
    .getByRole('table', { name: 'Componentes del bus' })
    .getByRole('button', { name: /^Abrir / })
    .first()
    .click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.screenshot({ path: 'test-results/local-ficha-component-detail.png' });
  await page.getByRole('dialog').getByRole('button', { name: 'Cerrar' }).click();

  const componentResponse = await page.request.get(
    'http://127.0.0.1:8002/ficha/componentes?offset=0&limit=1',
  );
  expect(componentResponse.ok()).toBeTruthy();
  const componentPanel = await componentResponse.json();
  expect(componentPanel.items.length).toBeGreaterThan(0);
  const component = componentPanel.items[0];
  await openView(page, 'Flota', 'Estado de piezas');
  await page
    .getByRole('textbox', { name: 'Buscar componente o código', exact: true })
    .fill(component.component);
  await page
    .getByRole('list', { name: 'Componentes de Estado de piezas' })
    .getByRole('listitem')
    .filter({ has: page.getByText(component.system || 'Sin sistema', { exact: true }) })
    .getByRole('button', { name: component.component, exact: true })
    .click();
  await expect(
    page.getByRole('heading', { name: component.component, exact: true, level: 1 }),
  ).toBeVisible();
  const componentBus = page
    .getByRole('table', { name: 'Estado del componente por bus' })
    .getByRole('button', { name: /^Abrir detalle del padrón / })
    .first();
  await expect(componentBus).toBeVisible();
  await page.screenshot({ path: 'test-results/local-ficha-by-component.png', fullPage: true });
  await componentBus.click();
  const componentDialog = page.getByRole('dialog', { name: component.component, exact: true });
  await expect(componentDialog).toBeVisible();
  await componentDialog.getByRole('button', { name: 'Cerrar', exact: true }).click();

  await openView(page, 'Flota', 'Comparar críticos');
  await page.getByRole('button', { name: 'Elegir componentes', exact: true }).click();
  const picker = page.getByRole('dialog', { name: 'Seleccionar componentes críticos' });
  const criticalOptions = picker
    .getByRole('group', { name: 'Elegir componentes críticos' })
    .getByRole('checkbox');
  await criticalOptions.nth(0).check();
  await criticalOptions.nth(1).check();
  await picker.getByRole('button', { name: 'Listo', exact: true }).click();
  await page
    .getByRole('table', { name: 'Comparación de buses' })
    .getByRole('button', { name: /^Padrón / })
    .first()
    .click();
  await expect(page.getByRole('table', { name: /^Componentes del padrón / })).toBeVisible();
  await page.screenshot({
    path: 'test-results/local-ficha-critical-comparison.png',
    fullPage: true,
  });

  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({
    path: 'test-results/local-ficha-critical-comparison-mobile.png',
    fullPage: true,
  });
  expect(errors).toEqual([]);
  console.log(
    'Ficha live: vehicle, fleet-component and critical comparison passed read-only desktop/mobile.',
  );
} finally {
  await browser.close();
}
