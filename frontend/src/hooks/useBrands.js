import { useState, useEffect, useCallback } from 'react'
import apiClient from '../services/api'
import { useApp } from '../contexts/AppContext'

export function useBrands() {
  const { showLoading, hideLoading, showToast } = useApp()
  
  const [brands, setBrands] = useState([])
  const [loading, setLoading] = useState(false)
  const [searchTerm, setSearchTerm] = useState('')

  const loadBrands = useCallback(async () => {
    try {
      setLoading(true)
      const response = await apiClient.getBrands({ limit: 1000 })
      if (response?.brands) {
        setBrands(response.brands)
      }
    } catch (error) {
      console.error('Failed to load brands:', error)
      showToast(error.message || 'Failed to load brands', 'error')
    } finally {
      setLoading(false)
    }
  }, [showToast])

  useEffect(() => {
    loadBrands()
  }, [loadBrands])

  const filteredBrands = brands.filter(brand => {
    if (!searchTerm) return true
    const search = searchTerm.toLowerCase()
    return (
      brand.name?.toLowerCase().includes(search) ||
      brand.description?.toLowerCase().includes(search)
    )
  })

  const createBrand = useCallback(async (brandData) => {
    try {
      showLoading('Creating brand...')
      const brand = await apiClient.createBrand(brandData)
      showToast('Brand created successfully', 'success')
      await loadBrands()
      return brand
    } catch (error) {
      console.error('Failed to create brand:', error)
      showToast(error.message || 'Failed to create brand', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [loadBrands, showLoading, hideLoading, showToast])

  const updateBrand = useCallback(async (id, brandData) => {
    try {
      showLoading('Updating brand...')
      const brand = await apiClient.updateBrand(id, brandData)
      showToast('Brand updated successfully', 'success')
      await loadBrands()
      return brand
    } catch (error) {
      console.error('Failed to update brand:', error)
      showToast(error.message || 'Failed to update brand', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [loadBrands, showLoading, hideLoading, showToast])

  const deleteBrand = useCallback(async (id) => {
    try {
      showLoading('Deleting brand...')
      await apiClient.deleteBrand(id)
      showToast('Brand deleted successfully', 'success')
      await loadBrands()
    } catch (error) {
      console.error('Failed to delete brand:', error)
      showToast(error.message || 'Failed to delete brand', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [loadBrands, showLoading, hideLoading, showToast])

  return {
    brands: filteredBrands,
    loading,
    searchTerm,
    setSearchTerm,
    loadBrands,
    createBrand,
    updateBrand,
    deleteBrand,
  }
}

export default useBrands

