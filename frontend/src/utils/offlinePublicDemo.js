import fixtures from './offlinePublicDemoData.js';

// Only owned, HTTPS TrustLens review-preview hostnames use the bundled
// snapshot; local and production public demo behavior remains unchanged.
export function isOwnedReviewPreview(loc = globalThis.location) {
  return loc?.protocol === 'https:' &&
    /^trustlens-[a-z0-9-]+-topovistas-projects\.vercel\.app$/.test(loc.hostname);
}

// There is intentionally no network, method/target/header input, route,
// credential handling, or runtime proxy: these are three frozen public facts
// from the authentic fixed demo endpoint, never a private workspace.
export function getOfflinePublicDemoCase(id, signal) {
  if (!['review','missing','unrelated'].includes(id)) throw new Error('Unknown demo case');
  if (signal?.aborted) throw new DOMException('Offline sample cancelled','AbortError');
  return structuredClone(fixtures[id]);
}
