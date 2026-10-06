import type { Page } from '@playwright/test';

export async function openNavigation(page: Page) {
  const reveal = page.getByRole('button', { name: 'Abrir navegación', exact: true });
  if ((await reveal.isVisible()) && (await reveal.getAttribute('aria-expanded')) === 'false') {
    // Keyboard activation also exercises the explicit alternative to hover.
    await reveal.focus();
    await reveal.press('Enter');
  }
}

export async function openView(page: Page, name: string) {
  await openNavigation(page);
  const toggle = page.getByRole('button', { name: /^Vistas de / });
  if ((await toggle.isVisible()) && (await toggle.getAttribute('aria-expanded')) === 'false') {
    await toggle.click();
  }
  await page
    .getByRole('navigation', { name: /^Vistas de / })
    .getByRole('link', { name, exact: true })
    .click();
}
