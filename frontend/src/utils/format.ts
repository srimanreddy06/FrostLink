export function formatDateTime(iso?: string | null): string {
  if (!iso) return 'N/A'
  return new Date(iso).toLocaleString()
}

export function formatShortDate(iso?: string | null): string {
  if (!iso) return 'N/A'
  return new Date(iso).toLocaleDateString()
}
