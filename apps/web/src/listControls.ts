export interface FilterOption {
  value: string;
  label: string;
}

export function filterLabel(options: readonly FilterOption[], value: string) {
  return options.find((option) => option.value === value)?.label;
}

export function toggleFilterSelection(selected: readonly string[], value: string) {
  return selected.includes(value)
    ? selected.filter((item) => item !== value)
    : [...selected, value].sort();
}

export function fleetOffset(raw: string | null) {
  const value = Number(raw);
  return Number.isFinite(value) ? Math.max(0, Math.floor(value)) : 0;
}

export function fleetPageRange(
  total: number,
  offset: number,
  limit: number,
): [number, number] | null {
  return total && offset < total ? [offset + 1, Math.min(offset + limit, total)] : null;
}

export function fleetPageControls(
  offset: number,
  limit: number,
  busy: boolean,
  reachedEnd: boolean,
) {
  return {
    previous: Math.max(0, offset - limit),
    next: offset + limit,
    previousDisabled: !offset || busy,
    nextDisabled: reachedEnd || busy,
  };
}

export function fleetPageState(total: number, offset: number, limit: number, busy: boolean) {
  return {
    range: fleetPageRange(total, offset, limit),
    showButtons: total > limit || offset > 0,
    ...fleetPageControls(offset, limit, busy, offset + limit >= total),
  };
}

export function fleetPageCaption(range: [number, number] | null, total: string) {
  return range ? `${range[0]}–${range[1]} de ${total}` : '0 resultados';
}
