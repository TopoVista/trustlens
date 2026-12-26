import React from 'react';

// Keep the boundary local to the map: editor, headers, and other navigation
// must continue to render if the visual graph or a graph view throws.
export default class GraphErrorBoundary extends React.Component {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  retry = () => this.setState({ failed: false });
  render() {
    return this.state.failed ? this.props.fallback(this.retry) : this.props.children;
  }
}
