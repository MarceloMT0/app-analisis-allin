import { chromium, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

// Real-data verification with all writes blocked, including classification and activity.
await mkdir('test-results', { recursive: true });
const browser = await chromium.launch();
try {
  const root = 'http://127.0.0.1:8002';
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.route('**/*', (route) =>
    ['GET', 'HEAD'].includes(route.request().method()) ? route.continue() : route.abort(),
  );
  let candidate;
  for (let offset = 0; !candidate; offset += 100) {
    const response = await page.request.get(
      `${root}/preventivos/componentes?activity=all&status=unclassified&limit=100&offset=${offset}`,
    );
    expect(response.ok()).toBeTruthy();
    const panel = await response.json();
    candidate = panel.items.find(
      (item) =>
        !item.erp_name &&
        !item.imported_component &&
        !item.plan_usages.length &&
        item.classification_version === null &&
        item.erp_movement_count > 0,
    );
    if (offset + 100 >= panel.total) break;
  }
  expect(candidate).toBeTruthy();
  const detailResponse = await page.request.get(
    `${root}/preventivos/componentes/${encodeURIComponent(candidate.code)}`,
  );
  expect(detailResponse.ok()).toBeTruthy();
  const detail = await detailResponse.json();
  expect(detail.item.status).toBe('unclassified');
  expect(detail.item.effective_component).toBe('');
  expect(detail.erp_descriptions.length).toBeGreaterThan(0);
  await page.goto(
    `${root}/app/componentes/codigos?query=${encodeURIComponent(candidate.code)}&activity=all`,
  );
  const row = page
    .getByRole('row')
    .filter({ has: page.getByRole('button', { name: candidate.code, exact: true }) });
  await expect(row).toHaveCount(1);
  await expect(row).toContainText('Sin clasificar');
  await expect(row).toContainText(detail.erp_descriptions[0].description);
  await page.screenshot({ path: 'test-results/local-output-only-code.png' });
  await row.getByRole('button', { name: candidate.code, exact: true }).click();
  const dialog = page.getByRole('dialog', { name: candidate.code, exact: true });
  await expect(dialog.getByLabel('Componente controlado', { exact: true })).toHaveValue('');
  await expect(dialog.getByRole('button', { name: 'Guardar', exact: true })).toBeDisabled();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await dialog.evaluate((element) => element.scrollWidth <= element.clientWidth + 1)).toBe(
    true,
  );
  await page.screenshot({ path: 'test-results/local-output-only-code-mobile.png' });
  expect(errors).toEqual([]);
  console.log(
    'Output-only code appears once, remains unclassified and opens with ERP evidence; desktop/mobile passed, writes blocked.',
  );
} finally {
  await browser.close();
}
