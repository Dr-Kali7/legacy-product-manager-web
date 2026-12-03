import { useCallback } from 'react'
import apiClient from '../services/api'

/**
 * Custom hook for API calls
 * Provides a React-friendly interface to the API client
 */
export function useApi() {
  const api = apiClient

  const request = useCallback(async (endpoint, options) => {
    return api.request(endpoint, options)
  }, [])

  return {
    api,
    request,
    setToken: api.setToken.bind(api),
    clearToken: api.clearToken.bind(api),
  }
}

export default useApi

