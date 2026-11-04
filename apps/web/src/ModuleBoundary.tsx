import { Component, type ReactNode } from 'react';
import { Empty } from './ui';

export class ModuleBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    return this.state.failed ? (
      <Empty title="No se pudo cargar esta vista">
        <button className="button" onClick={() => window.location.reload()}>
          Recargar página
        </button>
      </Empty>
    ) : (
      this.props.children
    );
  }
}
