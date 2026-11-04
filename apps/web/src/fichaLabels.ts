// Keep published state identifiers and saved filters compatible with earlier calculations.
export const fichaStateLabel = (value: string) =>
  value === 'Proximo' ? 'Próximo' : value === 'Sin registro' ? 'Sin cambio registrado' : value;
