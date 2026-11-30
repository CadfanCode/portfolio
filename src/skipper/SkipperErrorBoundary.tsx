import { Component } from 'react'
import type { ReactNode } from 'react'

type Props = { onError: () => void; children: ReactNode }

/**
 * Catches a failed chunk import or a throw inside the lazy scene. The visit is
 * an easter egg: if it breaks it ends silently, with nothing shown and no retry,
 * rather than taking the portfolio's own canvas down with it.
 */
export class SkipperErrorBoundary extends Component<Props, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch() {
    this.props.onError()
  }

  render() {
    return this.state.failed ? null : this.props.children
  }
}
