const calculationKeys = [
  'stockCalculation',
  'analysisCalculation',
  'partsCalculation',
  'vehicleCalculation',
  'criticalCalculation',
  'historyCalculation',
  'liquidCalculation',
  'scheduleCalculation',
  'alertsCalculation',
  'mileageCalculation',
];

function outputsCalculation(url: URL) {
  if (url.pathname === '/app/datos/salidas/repeticiones')
    return url.searchParams.get('repeatedCalculation');
  const view = url.searchParams.get('view');
  if (url.pathname === '/app/datos/salidas' && view !== 'resumen' && view !== 'componente')
    return url.searchParams.get('outputsCalculation');
  return null;
}

export function publicationCoverageCalculation(url: URL, latest: string | null) {
  for (const key of calculationKeys) {
    const calculation = url.searchParams.get(key);
    if (calculation) return calculation;
  }
  return outputsCalculation(url) || latest;
}
