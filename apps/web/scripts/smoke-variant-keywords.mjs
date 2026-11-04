import { chromium, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

// Live keyword/evidence review only. Saving and associating codes remain blocked.
await mkdir('test-results', { recursive: true });
const browser = await chromium.launch();
try {
  const root = 'http://127.0.0.1:8002';
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.route('**/*', (route) => {
    const request = route.request();
    const preview =
      request.method() === 'POST' &&
      /\/compatibilidades\/variantes\/[^/]+\/sugerencias$/.test(new URL(request.url()).pathname);
    return ['GET', 'HEAD'].includes(request.method()) || preview ? route.continue() : route.abort();
  });
  const panel = await (
    await page.request.get(
      `${root}/preventivos/componentes/compatibilidades?component=ACEITE%20MOTOR`,
    )
  ).json();
  const variant = panel.variants.find((v) => v.name === 'ACEITE 10W40');
  expect(variant).toBeTruthy();
  const catalog = await (
    await page.request.get(`${root}/preventivos/componentes?status=unclassified&limit=100`)
  ).json();
  const candidate = catalog.items.find(
    (item) => item.is_active !== false && item.erp_description?.length,
  );
  expect(candidate).toBeTruthy();
  const word = candidate.erp_description.split(/\s+/).find((token) => token.length >= 4);
  expect(word).toBeTruthy();
  const pattern = '*' + word.replace(/[~*?]/g, '~$&') + '*';
  const preview = await page.request.post(
    `${root}/preventivos/componentes/compatibilidades/variantes/${variant.id}/sugerencias`,
    { data: { patterns: [pattern] } },
  );
  expect(preview.ok()).toBeTruthy();
  expect((await preview.json()).items.some((row) => row.code === candidate.code)).toBe(true);
  await page.goto(`${root}/app/componentes/controlados?edit_component=ACEITE%20MOTOR`);
  const board = page.getByRole('dialog', { name: 'ACEITE MOTOR', exact: true });
  await board.getByRole('heading', { name: 'Sin clasificar', exact: true }).waitFor();
  await board.getByLabel(`Opciones de ${variant.name}`, { exact: true }).click();
  await board
    .locator(`[data-scope="${variant.id}"]`)
    .getByRole('button', { name: 'Palabras clave', exact: true })
    .click();
  const dialog = page.getByRole('dialog', { name: 'Palabras clave', exact: true });
  const input = dialog.getByRole('textbox', { name: 'Nueva palabra clave', exact: true });
  await input.fill('*10*w*40*');
  await dialog.getByRole('button', { name: 'Añadir', exact: true }).click();
  await expect(dialog.getByText('*10*w*40*', { exact: true })).toBeVisible();
  await page.screenshot({ path: 'test-results/local-variant-keywords-example.png' });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await dialog.evaluate((e) => e.scrollWidth <= e.clientWidth + 1)).toBe(true);
  await page.screenshot({ path: 'test-results/local-variant-keywords-mobile.png' });
  await dialog.getByRole('button', { name: 'Cerrar', exact: true }).click();
  await board.getByRole('button', { name: 'Todos', exact: true }).click();
  await board
    .getByRole('textbox', { name: 'Buscar código o producto', exact: true })
    .fill(candidate.code);
  await expect(board.locator(`.cw-inbox [data-code="${candidate.code}"]`)).toBeVisible({
    timeout: 30_000,
  });
  await page.screenshot({ path: 'test-results/local-variant-keywords-matches.png' });
  expect(errors).toEqual([]);
  expect(
    (
      await (
        await page.request.get(
          `${root}/preventivos/componentes/${encodeURIComponent(candidate.code)}`,
        )
      ).json()
    ).item.status,
  ).toBe('unclassified');
  console.log(
    'Excel-style preview, real unclassified code evidence and desktop/mobile passed; operational writes blocked.',
  );
} finally {
  await browser.close();
}
