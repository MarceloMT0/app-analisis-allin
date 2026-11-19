import { X } from 'lucide-react';
import './styles/analysis-scope.css';

/** Keep an inherited exact identity visible, including a genuinely empty system. */
export function AnalysisScopeFilter({ value, clear }: { value: string | null; clear: () => void }) {
  if (!value) return null;
  let label = 'Componente inválido';
  try {
    const pair = JSON.parse(value);
    if (Array.isArray(pair) && pair.length === 2 && pair.every((item) => typeof item === 'string'))
      label = `${pair[0]} · ${pair[1] || 'Sin sistema'}`;
  } catch {
    /* The reader reports invalid scope; it can still be removed here. */
  }
  return (
    <button
      className="analysis-scope-filter"
      onClick={clear}
      aria-label={'Quitar alcance: ' + label}
    >
      {label}
      <X size={15} aria-hidden="true" />
    </button>
  );
}
