import { useState, useEffect, useCallback } from 'react'
import apiClient from '../services/api'
import { useApp } from '../contexts/AppContext'

export function usePacks() {
  const { showLoading, hideLoading, showToast } = useApp()
  
  const [packs, setPacks] = useState([])
  const [loading, setLoading] = useState(false)
  const [searchTerm, setSearchTerm] = useState('')

  const loadPacks = useCallback(async () => {
    try {
      setLoading(true)
      const response = await apiClient.getPacks()
      if (response?.packs) {
        setPacks(response.packs)
      }
    } catch (error) {
      console.error('Failed to load packs:', error)
      showToast(error.message || 'Failed to load packs', 'error')
    } finally {
      setLoading(false)
    }
  }, [showToast])

  useEffect(() => {
    loadPacks()
  }, [loadPacks])

  const filteredPacks = packs.filter(pack => {
    if (!searchTerm) return true
    const search = searchTerm.toLowerCase()

    if (
      pack.pack_name?.toLowerCase().includes(search) ||
      pack.id?.toLowerCase().includes(search)
    ) {
      return true
    }

    if (pack.products && Array.isArray(pack.products)) {
      return pack.products.some(product => 
        product.sku?.toLowerCase().includes(search)
      )
    }
    
    return false
  })

  const createPack = useCallback(async (packData) => {
    try {
      showLoading('Creating pack...')
      const pack = await apiClient.createPack(packData)
      showToast('Pack created successfully', 'success')
      await loadPacks()
      return pack
    } catch (error) {
      console.error('Failed to create pack:', error)
      showToast(error.message || 'Failed to create pack', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [loadPacks, showLoading, hideLoading, showToast])

  const updatePack = useCallback(async (id, packData) => {
    try {
      showLoading('Updating pack...')
      const pack = await apiClient.updatePack(id, packData)
      showToast('Pack updated successfully', 'success')
      await loadPacks()
      return pack
    } catch (error) {
      console.error('Failed to update pack:', error)
      showToast(error.message || 'Failed to update pack', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [loadPacks, showLoading, hideLoading, showToast])

  const deletePack = useCallback(async (id) => {
    try {
      showLoading('Deleting pack...')
      await apiClient.deletePack(id)
      showToast('Pack deleted successfully', 'success')
      await loadPacks()
    } catch (error) {
      console.error('Failed to delete pack:', error)
      showToast(error.message || 'Failed to delete pack', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [loadPacks, showLoading, hideLoading, showToast])

  return {
    packs: filteredPacks,
    loading,
    searchTerm,
    setSearchTerm,
    loadPacks,
    createPack,
    updatePack,
    deletePack,
  }
}

export default usePacks

