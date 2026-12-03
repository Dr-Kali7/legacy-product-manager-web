import { useState, useEffect, useCallback } from 'react'
import apiClient from '../services/api'
import { useApp } from '../contexts/AppContext'

export function useChannels() {
  const { showToast } = useApp()
  
  const [channels, setChannels] = useState([])
  const [loading, setLoading] = useState(false)
  const [searchTerm, setSearchTerm] = useState('')

  const loadChannels = useCallback(async () => {
    try {
      setLoading(true)
      const response = await apiClient.getChannels({ limit: 1000 })
      if (response?.channels) {
        setChannels(response.channels)
      }
    } catch (error) {
      console.error('Failed to load channels:', error)
      showToast(error.message || 'Failed to load channels', 'error')
    } finally {
      setLoading(false)
    }
  }, [showToast])

  useEffect(() => {
    loadChannels()
  }, [loadChannels])

  const filteredChannels = channels.filter(channel => {
    if (!searchTerm) return true
    const search = searchTerm.toLowerCase()
    return (
      channel.name?.toLowerCase().includes(search) ||
      channel.description?.toLowerCase().includes(search) ||
      (channel.provider && String(channel.provider).toLowerCase().includes(search))
    )
  })

  const createChannel = useCallback(async (channelData) => {
    try {
      const channel = await apiClient.createChannel(channelData)
      showToast('Channel created successfully', 'success')
      await loadChannels()
      return channel
    } catch (error) {
      console.error('Failed to create channel:', error)
      showToast(error.message || 'Failed to create channel', 'error')
      throw error
    }
  }, [loadChannels, showToast])

  const updateChannel = useCallback(async (id, channelData) => {
    try {
      const channel = await apiClient.updateChannel(id, channelData)
      showToast('Channel updated successfully', 'success')
      await loadChannels()
      return channel
    } catch (error) {
      console.error('Failed to update channel:', error)
      showToast(error.message || 'Failed to update channel', 'error')
      throw error
    }
  }, [loadChannels, showToast])

  const deleteChannel = useCallback(async (id) => {
    try {
      await apiClient.deleteChannel(id)
      showToast('Channel deleted successfully', 'success')
      await loadChannels()
    } catch (error) {
      console.error('Failed to delete channel:', error)
      showToast(error.message || 'Failed to delete channel', 'error')
      throw error
    }
  }, [loadChannels, showToast])

  return {
    channels: filteredChannels,
    loading,
    searchTerm,
    setSearchTerm,
    loadChannels,
    createChannel,
    updateChannel,
    deleteChannel,
  }
}

export default useChannels
