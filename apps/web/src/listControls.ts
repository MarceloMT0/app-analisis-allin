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

export function fleetPageState(total: number, offset: number, limit: number, busy: boolean) {
  return {
    range: total && offset < total ? [offset + 1, Math.min(offset + limit, total)] : null,
    showButtons: total > limit || offset > 0,
    previous: Math.max(0, offset - limit),
    next: offset + limit,
    previousDisabled: !offset || busy,
    nextDisabled: offset + limit >= total || busy,
  };
}
