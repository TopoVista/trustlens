export function storageNotice(stats) {
  if (stats?.storage_backend === 'postgres' && stats.durable === true) {
    return 'Managed Postgres storage is configured for this workspace. Free-tier availability and retention remain limited. Keep your original files; do not upload sensitive or irreplaceable material.';
  }
  return 'This hosted workspace may use temporary storage. Do not upload sensitive or irreplaceable material; restart may remove stored sources. Keep your original files.';
}
