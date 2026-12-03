import { useState, useEffect, useCallback, useRef } from 'react'
import apiClient from '../services/api'
import { useApp } from '../contexts/AppContext'
import { useSettings } from '../contexts/SettingsContext'

export function useProducts() {
  const { showLoading, hideLoading, showToast } = useApp()
  const { preferences, settings } = useSettings()
  
  const [products, setProducts] = useState([])
  const [currentPage, setCurrentPage] = useState(1)
  const [perPage, setPerPage] = useState(25)
  const [total, setTotal] = useState(0)
  const [filters, setFilters] = useState({})
  const [sortField, setSortField] = useState(null)
  const [sortDirection, setSortDirection] = useState(null)
  const [loading, setLoading] = useState(false)
  const [visibleColumns, setVisibleColumns] = useState([
    'image', 'sku', 'title', 'brand', 'categorie', 'pa', 'stock',
    'weight', 'channels', 'is_dangerous', 'is_dropshipping', 'is_clearance', 'barcode', 'batchcode', 'metafields'
  ])
  
  useEffect(() => {
    // Backend returns itemsPerPage at root level (preferences.itemsPerPage) or nested (preferences.display.itemsPerPage)
    const itemsPerPage = preferences?.itemsPerPage || preferences?.display?.itemsPerPage
    if (itemsPerPage) {
      setPerPage(itemsPerPage)
    }
    const visibleCols = preferences?.visibleColumns || preferences?.display?.visibleColumns
    if (visibleCols && Array.isArray(visibleCols)) {
      setVisibleColumns(visibleCols)
    }
  }, [preferences])

  const loadProducts = useCallback(async () => {
    try {
      setLoading(true)

      const currentLanguage = settings?.general?.language || preferences?.language || 'en'

      const params = {
        page: currentPage,
        per_page: perPage,
        lang: currentLanguage,
      }

      Object.keys(filters).forEach(key => {
        const value = filters[key]
        if (value !== null && value !== undefined && value !== '') {
          params[key] = value
        }
      })
      
      if (sortField && sortDirection) {
        params.sort_field = sortField
        params.sort_direction = sortDirection
      }
      
      const response = await apiClient.getProducts(params)
      
      if (response && response.products) {
        setProducts(response.products)
        setTotal(response.total || 0)
      }
    } catch (error) {
      console.error('Failed to load products:', error)
      showToast(error.message || 'Failed to load products', 'error')
    } finally {
      setLoading(false)
    }
  }, [currentPage, perPage, filters, sortField, sortDirection, settings?.general?.language, preferences?.language, showToast])

  useEffect(() => {
    loadProducts()
  }, [loadProducts])

  const applyFilters = useCallback((newFilters) => {
    setFilters(prev => {
      const updated = { ...prev }
      Object.keys(newFilters).forEach(key => {
        const value = newFilters[key]
        if (value === null || value === undefined) {
          delete updated[key]
        } else {
          updated[key] = value
        }
      })
      return updated
    })
    setCurrentPage(1)
  }, [])

  const clearFilters = useCallback(() => {
    setFilters({})
    setCurrentPage(1)
  }, [])

  const handleSort = useCallback((field) => {
    if (sortField === field) {
      if (sortDirection === 'asc') {
        setSortDirection('desc')
      } else if (sortDirection === 'desc') {
        setSortField(null)
        setSortDirection(null)
      } else {
        setSortDirection('asc')
      }
    } else {
      setSortField(field)
      setSortDirection('asc')
    }
    setCurrentPage(1)
  }, [sortField, sortDirection])

  const clearSorting = useCallback(() => {
    setSortField(null)
    setSortDirection(null)
    setCurrentPage(1)
  }, [])

  const createProduct = useCallback(async (productData) => {
    try {
      showLoading('Creating product...')
      const currentLanguage = settings?.general?.language || preferences?.language || 'en'
      const dataWithLang = { ...productData, lang: currentLanguage }

      const product = await apiClient.createProduct(dataWithLang)
      // Clear cache to ensure fresh data on next load
      apiClient.clearCache()
      showToast('Product created successfully', 'success')
      await loadProducts()
      return product
    } catch (error) {
      console.error('Failed to create product:', error)
      showToast(error.message || 'Failed to create product', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [loadProducts, showLoading, hideLoading, showToast, settings, preferences])

  const updateProduct = useCallback(async (id, productData) => {
    try {
      showLoading('Updating product...')
      const currentLanguage = settings?.general?.language || preferences?.language || 'en'
      const dataWithLang = { ...productData, lang: currentLanguage }

      const product = await apiClient.updateProduct(id, dataWithLang)
      // Clear cache to ensure fresh data on next load
      apiClient.clearCache()
      showToast('Product updated successfully', 'success')
      await loadProducts()
      return product
    } catch (error) {
      console.error('Failed to update product:', error)
      showToast(error.message || 'Failed to update product', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [loadProducts, showLoading, hideLoading, showToast, settings, preferences])

  const deleteProduct = useCallback(async (id) => {
    try {
      showLoading('Deleting product...')
      await apiClient.deleteProduct(id)
      // Clear cache to ensure fresh data on next load
      apiClient.clearCache()
      showToast('Product deleted successfully', 'success')
      await loadProducts()
    } catch (error) {
      console.error('Failed to delete product:', error)
      showToast(error.message || 'Failed to delete product', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [loadProducts, showLoading, hideLoading, showToast])

  const getProduct = useCallback(async (id) => {
    try {
      const currentLanguage = settings?.general?.language || preferences?.language || 'en'
      const product = await apiClient.getProduct(id, { lang: currentLanguage })
      return product
    } catch (error) {
      console.error('Failed to get product:', error)
      showToast(error.message || 'Failed to get product', 'error')
      throw error
    }
  }, [settings?.general?.language, preferences?.language, showToast])

  return {
    products,
    currentPage,
    setCurrentPage,
    perPage,
    total,
    filters,
    sortField,
    sortDirection,
    loading,
    visibleColumns,
    setVisibleColumns,
    loadProducts,
    applyFilters,
    clearFilters,
    handleSort,
    clearSorting,
    createProduct,
    updateProduct,
    deleteProduct,
    getProduct,
  }
}

export default useProducts

