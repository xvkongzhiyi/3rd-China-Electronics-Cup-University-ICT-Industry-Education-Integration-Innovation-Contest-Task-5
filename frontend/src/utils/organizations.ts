import type { OrganizationSuggestion } from '@/types/api'

export function addUniqueOrganization(current: OrganizationSuggestion[], candidate: OrganizationSuggestion | null): OrganizationSuggestion[] {
  if (!candidate || current.some((item) => item.id === candidate.id)) return current
  return [...current, candidate]
}

export function hasValidOrganizationSet(items: OrganizationSuggestion[]): boolean {
  return new Set(items.map((item) => item.id)).size >= 2
}
