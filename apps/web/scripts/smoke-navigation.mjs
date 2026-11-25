async function activate(target) {
  await target.focus();
  await target.press('Enter');
}

async function openControl(page, name) {
  const button = page.getByRole('button', { name, exact: true });
  if ((await button.isVisible()) && (await button.getAttribute('aria-expanded')) === 'false') {
    await activate(button);
  }
}

const mobileMenu = 'Menú de Allin';

export async function openView(page, area, name) {
  await openControl(page, 'Abrir navegación');
  await openControl(page, mobileMenu);
  const navigation = page.getByRole('navigation', { name: 'Áreas de Allin', exact: true });
  const areaLink = navigation.getByRole('link', { name: area, exact: true });
  if ((await areaLink.getAttribute('aria-current')) !== 'page') {
    await activate(areaLink);
    // Changing areas closes the mobile menu before the new views are shown.
    await openControl(page, mobileMenu);
  }
  await activate(
    navigation
      .getByRole('navigation', { name: `Vistas de ${area}`, exact: true })
      .getByRole('link', { name, exact: true }),
  );
}
