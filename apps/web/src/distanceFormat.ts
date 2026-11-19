const formatter = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 0 });
const signedFormatter = new Intl.NumberFormat('es-PE', {
  maximumFractionDigits: 0,
  signDisplay: 'exceptZero',
});

/** Presentation only: retain the original distance in data, forms and calculations. */
export function kilometers(value: number | null | undefined, signed = false): string {
  if (value == null) return '—';
  // Avoid displaying a negative zero for distances smaller than half a kilometer.
  const displayed = Math.abs(value) < 0.5 ? 0 : value;
  return (signed ? signedFormatter : formatter).format(displayed);
}

export const isKilometerUnit = (unit: string) => /^km(?:$|\s|\/)/i.test(unit.trim());
