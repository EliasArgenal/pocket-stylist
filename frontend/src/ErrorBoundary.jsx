// Last line of defence: if a page throws while rendering, show a message with
// a reload button instead of a blank screen.
import { Component } from "react";

export default class ErrorBoundary extends Component {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error, info) {
    console.error("Page crashed:", error, info);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="page-error" role="alert">
        <p className="closet-status closet-status-error">Something went wrong showing this page.</p>
        <button type="button" className="upload-secondary-btn" onClick={() => window.location.reload()}>
          Reload
        </button>
      </div>
    );
  }
}
