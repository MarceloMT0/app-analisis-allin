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

  const response = await page.request.get('http://127.0.0.1:8000/ficha/padrones/2004');
  expect(response.ok()).toBeTruthy();
  const detail = await response.json();
  expect(detail.component_sheet.components.length).toBeGreaterThan(0);

  await page.goto('http://127.0.0.1:8000/app/ficha/vehiculos');
  await page.getByLabel('Buscar ficha por padrón o placa').fill('2004');
  await page.getByRole('row').filter({ hasText: '2004' }).click();

  await expect(page.getByRole('heading', { name: 'Padrón 2004' })).toBeVisible();
  await expect(page.locator('.ficha-system-card').first()).toBeVisible();
  await page.screenshot({ path: 'test-results/local-ficha-systems.png', fullPage: true });

  const firstToggle = page.locator('.ficha-system-toggle').first();
  if (await firstToggle.isVisible()) await firstToggle.click();
  await page.locator('.ficha-system-component').first().click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.screenshot({ path: 'test-results/local-ficha-component-detail.png' });
  await page.getByRole('dialog').getByRole('button', { name: 'Cerrar' }).click();

  const componentResponse = await page.request.get(
    'http://127.0.0.1:8000/ficha/componentes?offset=0&limit=1',
  );
  expect(componentResponse.ok()).toBeTruthy();
  const componentPanel = await componentResponse.json();
  expect(componentPanel.items.length).toBeGreaterThan(0);
  const component = componentPanel.items[0];
  await page.getByRole('link', { name: 'Componentes en flota' }).click();
  await page.getByLabel('Buscar ficha por componente').fill(component.component);
  await page.locator('.ficha-component-card').first().click();
  await expect(
    page.getByRole('heading', { name: component.component, exact: true, level: 1 }),
  ).toBeVisible();
  await expect(page.locator('.ficha-component-vehicle-card').first()).toBeVisible();
  await page.screenshot({ path: 'test-results/local-ficha-by-component.png', fullPage: true });
  await page.locator('.ficha-component-vehicle-card').first().click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.getByRole('dialog').getByRole('button', { name: 'Cerrar' }).click();

  await page.getByRole('button', { name: 'Volver a componentes' }).click();
  await page.getByLabel('Buscar ficha por componente').fill('');
  await page.getByRole('link', { name: 'Componentes críticos' }).click();
  const criticalOptions = page.getByRole('checkbox');
  await expect(criticalOptions.first()).toBeVisible();
  expect(await criticalOptions.count()).toBeGreaterThanOrEqual(2);
  await criticalOptions.nth(0).click();
  await criticalOptions.nth(1).click();
  await expect(page.getByLabel('Ranking de padrones')).toBeVisible();
  await expect(page.locator('.ficha-critical-ranking article').first()).toBeVisible();
  await page.locator('.ficha-critical-vehicle-summary').first().click();
  await expect(page.locator('.ficha-critical-component-list').first()).toBeVisible();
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
