export function costFormatter(maximumFractionDigits: number, missing: string) {
  const formatter = new Intl.NumberFormat('es-PE', {
    style: 'currency',
    currency: 'PEN',
    maximumFractionDigits,
  });
  return (value: number | null) => (value == null ? missing : formatter.format(value));
}
