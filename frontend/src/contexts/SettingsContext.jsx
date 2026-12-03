import React, { createContext, useContext, useState, useEffect, useCallback } from 'react'
import apiClient from '../services/api'
import { useApp } from './AppContext'
import { useAuth } from './AuthContext'

const SettingsContext = createContext(null)

export function SettingsProvider({ children }) {
  const [settings, setSettings] = useState(null)
  const [preferences, setPreferences] = useState(null)
  const [isLoading, setIsLoading] = useState(true)
  const { showToast } = useApp()
  const { isAuthenticated } = useAuth()

  const initializeFromServer = useCallback(async () => {
    try {
      setIsLoading(true)
      const [settingsData, preferencesData] = await Promise.all([
        apiClient.getSettings().catch(() => null),
        apiClient.getUserPreferences().catch(() => null),
      ])
      
      if (settingsData) {
        setSettings(settingsData)
      }
      
      let finalPreferencesData = preferencesData
      
      if (preferencesData) {
        // Check for preserved preferences from localStorage (e.g., after language change)
        const preservedPrefsStr = localStorage.getItem('preservedPreferences')
        if (preservedPrefsStr) {
          try {
            const preservedPrefs = JSON.parse(preservedPrefsStr)
            const mergedPreferences = {
              ...preferencesData,
              theme: preservedPrefs.theme,
              itemsPerPage: preservedPrefs.itemsPerPage,
              showImages: preservedPrefs.showImages,
            }
            setPreferences(mergedPreferences)
            try {
              await apiClient.updateUserPreferences(mergedPreferences)
            } catch (error) {
              console.error('Failed to restore preserved preferences:', error)
            }
            localStorage.removeItem('preservedPreferences')
            finalPreferencesData = mergedPreferences
          } catch (error) {
            console.error('Failed to parse preserved preferences:', error)
            localStorage.removeItem('preservedPreferences')
            setPreferences(preferencesData)
          }
        } else {
          setPreferences(preferencesData)
        }
        // Backend returns theme at root level (preferences.theme) or nested (preferences.display.theme)
        const theme = finalPreferencesData?.theme || finalPreferencesData?.display?.theme || settingsData?.display?.theme || 'light'
        const htmlElement = document.documentElement
        if (theme === 'dark') {
          htmlElement.setAttribute('data-bs-theme', 'dark')
        } else if (theme === 'auto') {
          const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches
          htmlElement.setAttribute('data-bs-theme', prefersDark ? 'dark' : 'light')
        } else {
          htmlElement.setAttribute('data-bs-theme', 'light')
        }
      }
    } catch (error) {
      console.error('Failed to load settings:', error)
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    if (isAuthenticated) {
      initializeFromServer()
    } else {
      setSettings(null)
      setPreferences(null)
      setIsLoading(false)
    }
  }, [isAuthenticated, initializeFromServer])

  useEffect(() => {
    // Don't run until settings have actually loaded — otherwise preferences is null,
    // theme defaults to 'light', and it overwrites the cached value from localStorage
    // that the inline script in index.html already applied correctly.
    if (preferences === null && settings === null) return

    // Backend returns theme at root level (preferences.theme) or nested (preferences.display.theme)
    const theme = preferences?.theme || preferences?.display?.theme || settings?.display?.theme || 'light'
    const htmlElement = document.documentElement

    if (theme === 'dark') {
      htmlElement.setAttribute('data-bs-theme', 'dark')
      localStorage.setItem('theme', 'dark')
    } else if (theme === 'auto') {
      const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches
      htmlElement.setAttribute('data-bs-theme', prefersDark ? 'dark' : 'light')
      localStorage.setItem('theme', 'auto')

      const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)')
      const handleChange = (e) => {
        htmlElement.setAttribute('data-bs-theme', e.matches ? 'dark' : 'light')
      }
      mediaQuery.addEventListener('change', handleChange)
      return () => mediaQuery.removeEventListener('change', handleChange)
    } else {
      htmlElement.setAttribute('data-bs-theme', 'light')
      localStorage.setItem('theme', 'light')
    }
  }, [preferences, preferences?.theme, preferences?.display?.theme, settings, settings?.display?.theme])

  const updateSettings = useCallback(async (settingsData) => {
    try {
      const updated = await apiClient.updateSettings(settingsData)
      setSettings(updated)
      showToast('Settings updated successfully', 'success')
      return updated
    } catch (error) {
      console.error('Failed to update settings:', error)
      showToast(error.message || 'Failed to update settings', 'error')
      throw error
    }
  }, [showToast])

  const updatePreferences = useCallback(async (preferencesData) => {
    try {
      const updated = await apiClient.updateUserPreferences(preferencesData)
      setPreferences(updated)
      showToast('Preferences updated successfully', 'success')
      return updated
    } catch (error) {
      console.error('Failed to update preferences:', error)
      showToast(error.message || 'Failed to update preferences', 'error')
      throw error
    }
  }, [showToast])

  const updateSetting = useCallback(async (category, key, value) => {
    try {
      const currentSettings = settings || {}
      const updatedSettings = {
        ...currentSettings,
        [category]: {
          ...currentSettings[category],
          [key]: value,
        },
      }
      return await updateSettings(updatedSettings)
    } catch (error) {
      throw error
    }
  }, [settings, updateSettings])

  const updatePreference = useCallback(async (category, key, value) => {
    try {
      const currentPreferences = preferences || {}
      const updatedPreferences = {
        ...currentPreferences,
        [category]: {
          ...currentPreferences[category],
          [key]: value,
        },
      }
      return await updatePreferences(updatedPreferences)
    } catch (error) {
      throw error
    }
  }, [preferences, updatePreferences])

  const value = {
    settings,
    preferences,
    isLoading,
    initializeFromServer,
    updateSettings,
    updatePreferences,
    updateSetting,
    updatePreference,
  }

  return (
    <SettingsContext.Provider value={value}>
      {children}
    </SettingsContext.Provider>
  )
}

export function useSettings() {
  const context = useContext(SettingsContext)
  if (!context) {
    throw new Error('useSettings must be used within SettingsProvider')
  }
  return context
}

