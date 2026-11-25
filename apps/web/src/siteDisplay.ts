export function siteDisplayName(code: string) {
  return code === '__none__' ? 'Sin sede' : code;
}

export function describeSites(sites?: readonly string[]) {
  if (!sites?.length) return null;
  const title = sites.map(siteDisplayName).join(' · ');
  return { title, label: sites.length > 1 ? 'Varias sedes · ' + title : title };
}
