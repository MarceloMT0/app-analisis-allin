import { chromium, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

// Read-only smoke of the real local app. Block any accidental write at the browser boundary.
await mkdir('test-results', { recursive: true });
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.route('**/*', (route) =>
    ['GET', 'HEAD'].includes(route.request().method()) ? route.continue() : route.abort(),
  );
  await page.goto('http://127.0.0.1:8000/app/preventivos/vehiculos');
  await expect(
    page.getByRole('heading', { name: 'Vehículos', exact: true, level: 1 }),
  ).toBeVisible();
  await expect(page.locator('.fleet-table tbody tr').first()).toBeVisible();
  await page.screenshot({ path: 'test-results/local-desktop.png', fullPage: true });
  await page.locator('.fleet-table tbody tr').first().locator('td').nth(1).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByText('Historial de mantenimientos', { exact: true })).toBeVisible();
  await page.screenshot({ path: 'test-results/local-detail.png' });
  await page.keyboard.press('Escape');
  await page.getByRole('link', { name: 'Alertas', exact: true }).click();
  await expect(page.locator('.alert-card').first()).toBeVisible();
  await page.getByRole('link', { name: 'Importar archivos', exact: true }).click();
  await expect(page.getByText('Publicado', { exact: true }).first()).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Actualizar desde Excel' })).toBeVisible();
  await expect(page.getByLabel('Elegir Excel actualizados')).toBeVisible();
  await page.screenshot({ path: 'test-results/local-imports.png', fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/local-imports-mobile.png', fullPage: true });
  expect(errors).toEqual([]);
  console.log('Real local UI: fleet, detail, alerts, imports passed; all writes blocked.');
} finally {
  await browser.close();
}
