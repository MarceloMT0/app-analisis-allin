export async function openView(page, name) {
  const reveal = page.getByRole('button', { name: 'Abrir navegación', exact: true });
  if (await reveal.isVisible()) {
    await reveal.focus();
    await reveal.press('Enter');
  }
  const toggle = page.getByRole('button', { name: /^Vistas de / });
  if ((await toggle.isVisible()) && (await toggle.getAttribute('aria-expanded')) === 'false') {
    await toggle.focus();
    await toggle.press('Enter');
  }
  const link = page
    .getByRole('navigation', { name: /^Vistas de / })
    .getByRole('link', { name, exact: true });
  await link.focus();
  await link.press('Enter');
}
