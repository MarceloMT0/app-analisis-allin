import { MoreHorizontal } from 'lucide-react';
import type { ReactNode } from 'react';

export function WorkspaceMenu({ label, children }: { label: string; children: ReactNode }) {
  return (
    <details
      className="cw-menu"
      onToggle={(event) => {
        if (!event.currentTarget.open) return;
        const current = event.currentTarget;
        current
          .closest('.component-workspace')
          ?.querySelectorAll<HTMLDetailsElement>('details.cw-menu[open]')
          .forEach((menu) => {
            if (menu !== current) menu.open = false;
          });
      }}
    >
      <summary className="icon-button" aria-label={label}>
        <MoreHorizontal size={19} />
      </summary>
      <div
        className="cw-popover"
        onClick={(event) => {
          if ((event.target as HTMLElement).closest('button'))
            event.currentTarget.closest('details')?.removeAttribute('open');
        }}
      >
        {children}
      </div>
    </details>
  );
}
