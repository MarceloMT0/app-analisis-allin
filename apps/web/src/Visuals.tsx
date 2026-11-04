import type { CSSProperties, ReactNode } from 'react';
import {
  Activity,
  BarChart3,
  Bell,
  Boxes,
  BusFront,
  CalendarClock,
  ClipboardList,
  FileSpreadsheet,
  History,
  Layers3,
  Repeat2,
  Tags,
  Wrench,
  Droplets,
  type LucideIcon,
} from 'lucide-react';

export const moduleIcons: Record<string, LucideIcon> = {
  alertas: Bell,
  ficha: BusFront,
  analisis: BarChart3,
  preventivos: Wrench,
  componentes: Boxes,
  proyeccion: CalendarClock,
};
const viewIcons: Record<string, LucideIcon> = {
  bandeja: Bell,
  configuracion: Wrench,
  vehiculos: BusFront,
  componentes: Boxes,
  'componentes-criticos': Activity,
  'consumo-liquidos': Droplets,
  resumen: BarChart3,
  'por-componente': Layers3,
  'vida-historica': History,
  'salidas-repetidas': Repeat2,
  alertas: Bell,
  importaciones: FileSpreadsheet,
  controlados: Boxes,
  codigos: Tags,
  planes: ClipboardList,
  pendientes: Activity,
  historial: History,
  preventiva: CalendarClock,
};
export function ViewIcon({ view }: { view: string }) {
  const Icon = viewIcons[view] ?? Layers3;
  return <Icon size={20} aria-hidden="true" />;
}

type SummaryItem = {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  icon: LucideIcon;
  tone?: 'attention';
  onClick?: () => void;
};
export function SummaryStrip({ label, items }: { label: string; items: SummaryItem[] }) {
  return (
    <div
      className="summary-strip"
      aria-label={label}
      style={{ '--summary-columns': items.length } as CSSProperties}
    >
      {items.map(({ icon: Icon, ...item }) => {
        const content = (
          <>
            <span className="summary-label">
              <Icon size={18} aria-hidden="true" />
              {item.label}
            </span>
            <strong className="summary-value">{item.value}</strong>
            {item.hint && <small className="summary-hint">{item.hint}</small>}
          </>
        );
        const className = `summary-item ${item.tone === 'attention' ? 'has-attention' : ''}`;
        return item.onClick ? (
          <button key={item.label} type="button" className={className} onClick={item.onClick}>
            {content}
          </button>
        ) : (
          <div key={item.label} className={className}>
            {content}
          </div>
        );
      })}
    </div>
  );
}

export function SectionHeading({
  icon: Icon,
  title,
  children,
}: {
  icon: LucideIcon;
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="visual-section-heading">
      <span className="visual-section-icon">
        <Icon size={21} aria-hidden="true" />
      </span>
      <div>
        <h3>{title}</h3>
        {children && <p>{children}</p>}
      </div>
    </div>
  );
}
