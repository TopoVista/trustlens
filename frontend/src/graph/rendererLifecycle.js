// Own a visual renderer session. A failed WebGL/graph initialization must not
// remove the workspace UI. Cleanup is best effort, idempotent and scoped to
// the renderer-only container, never to the rest of the document.
export function startRendererSession({ container, create, configure, onFailure }) {
  let renderer = null;
  let closed = false;
  const cleanup = () => {
    if (closed) return;
    closed = true;
    try { container.removeEventListener('webglcontextlost', fail, true); } catch { /* detached container */ }
    try { renderer?.kill(); } catch { /* renderer may be partially initialized */ }
    try { container.replaceChildren(); } catch { /* browser may have detached it */ }
  };
  const fail = () => {
    if (closed) return;
    cleanup();
    onFailure();
  };
  const guard = (callback) => (...args) => {
    if (closed) return undefined;
    try { return callback(...args); }
    catch { fail(); return undefined; }
  };

  container.addEventListener('webglcontextlost', fail, true);
  try {
    renderer = create();
    if (closed) {
      // A synchronous context-loss event may occur during construction.
      try { renderer?.kill(); } catch { /* best effort */ }
      container.replaceChildren();
    } else {
      configure(renderer, guard);
    }
  } catch {
    fail();
  }
  return cleanup;
}
