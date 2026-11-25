import { openView } from './smoke-navigation.mjs';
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
  await page.goto('http://127.0.0.1:8002/app/mantenimiento/programacion?states=&sort=padron_asc');
  await expect(
    page.getByRole('heading', { name: 'Programación de mantenimiento', exact: true, level: 1 }),
  ).toBeVisible();
  const scheduledBus = page.getByRole('button', { name: /^Abrir próximo MP del padrón / }).first();
  await expect(scheduledBus).toBeVisible();
  await page.screenshot({ path: 'test-results/local-desktop.png', fullPage: true });
  await scheduledBus.click();
  const detail = page.getByRole('dialog', { name: /^Padrón / });
  await detail.getByRole('tab', { name: 'Historial' }).click();
  await expect(detail.getByRole('heading', { name: 'Historial de mantenimientos' })).toBeVisible();
  await page.screenshot({ path: 'test-results/local-detail.png' });
  await page.keyboard.press('Escape');
  await expect(detail).toHaveCount(0);

  await openView(page, 'Alertas', 'Bandeja');
  await expect(page.getByRole('heading', { name: 'Alertas', exact: true, level: 1 })).toBeVisible();
  await expect(
    page
      .getByRole('navigation', { name: 'Páginas de alertas' })
      .or(page.getByText('Sin alertas con estos filtros', { exact: true })),
  ).toBeVisible();

  await openView(page, 'Datos', 'Importaciones');
  await expect(
    page.getByRole('heading', { name: 'Importaciones', exact: true, level: 1 }),
  ).toBeVisible();
  const imports = page.getByRole('navigation', { name: 'Vistas de importaciones' });
  await imports.getByRole('link', { name: 'Historial', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Lotes recientes', exact: true })).toBeVisible();
  await expect(page.getByRole('cell', { name: 'Publicado', exact: true }).first()).toBeVisible();
  await imports.getByRole('link', { name: 'Actualizar desde Excel', exact: true }).click();
  await expect(page.getByLabel('Elegir Excel actualizados')).toBeVisible();
  await page.screenshot({ path: 'test-results/local-imports.png', fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/local-imports-mobile.png', fullPage: true });
  expect(errors).toEqual([]);
  console.log('Real local UI: schedule, history, alerts and imports passed read-only.');
} finally {
  await browser.close();
}
