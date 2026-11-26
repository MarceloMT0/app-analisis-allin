import { useEffect, type RefObject } from 'react';

export function useOutsidePointer(
  open: boolean,
  root: RefObject<HTMLElement | null>,
  setOpen: (value: boolean) => void,
) {
  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [open, root, setOpen]);
}
