import { useQuery } from '@tanstack/react-query'
import { apiRequest } from '../client'
import type { components } from '../schema'

export type HealthReport = components['schemas']['HealthReport']
export type AIHealth = components['schemas']['AIHealth']

export const systemKeys = {
  health: ['system', 'health'] as const,
  ai: ['system', 'ai'] as const,
}

export const useHealth = () =>
  useQuery({ queryKey: systemKeys.health, queryFn: ({ signal }) => apiRequest<HealthReport>('/health', { signal }) })

/** The only source of the AI status in the frontend (frontend/AGENTS.md §11): names and models, never keys. */
export const useAiHealth = () =>
  useQuery({ queryKey: systemKeys.ai, queryFn: ({ signal }) => apiRequest<AIHealth>('/ai/health', { signal }) })
