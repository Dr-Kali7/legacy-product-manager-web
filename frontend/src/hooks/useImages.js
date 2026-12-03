import { useState, useEffect, useCallback } from 'react'
import apiClient from '../services/api'
import { useApp } from '../contexts/AppContext'

export function useImages() {
  const { showLoading, hideLoading, showToast } = useApp()
  
  const [images, setImages] = useState([])
  const [loading, setLoading] = useState(false)
  const [searchTerm, setSearchTerm] = useState('')

  const loadImages = useCallback(async () => {
    try {
      setLoading(true)
      const response = await apiClient.getImages()
      if (response?.images) {
        setImages(response.images)
      }
    } catch (error) {
      console.error('Failed to load images:', error)
      showToast(error.message || 'Failed to load images', 'error')
    } finally {
      setLoading(false)
    }
  }, [showToast])

  useEffect(() => {
    loadImages()
  }, [loadImages])

  const filteredImages = images.filter(image => {
    if (!searchTerm) return true
    const search = searchTerm.toLowerCase()
    return (
      image.filename?.toLowerCase().includes(search) ||
      image.id?.toLowerCase().includes(search) ||
      image.alt_text?.toLowerCase().includes(search) ||
      image.shopify_image_id?.toLowerCase().includes(search)
    )
  })

  const createImage = useCallback(async (imageData) => {
    try {
      showLoading('Uploading image...')
      const image = await apiClient.createImage(imageData)
      showToast('Image uploaded successfully', 'success')
      await loadImages()
      return image
    } catch (error) {
      console.error('Failed to create image:', error)
      showToast(error.message || 'Failed to upload image', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [loadImages, showLoading, hideLoading, showToast])

  const updateImage = useCallback(async (id, imageData) => {
    try {
      showLoading('Updating image...')
      const image = await apiClient.updateImage(id, imageData)
      showToast('Image updated successfully', 'success')
      await loadImages()
      return image
    } catch (error) {
      console.error('Failed to update image:', error)
      showToast(error.message || 'Failed to update image', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [loadImages, showLoading, hideLoading, showToast])

  const renameImageByUrl = useCallback(async (imageData) => {
    const pollRenameSyncStatus = async (taskId) => {
      const maxAttempts = 30

      for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
        await new Promise((resolve) => setTimeout(resolve, 2000))

        try {
          const syncStatus = await apiClient.getImageRenameSyncStatus(taskId)
          if (syncStatus.status === 'completed') {
            return
          }

          if (syncStatus.status === 'failed') {
            const errorDetails = syncStatus.errors?.length
              ? syncStatus.errors.join('; ')
              : 'Background sync failed'
            showToast(`Image rename sync failed: ${errorDetails}`, 'error')
            return
          }
        } catch (error) {
          console.error('Failed to get image rename sync status:', error)
          showToast(
            error.message || 'Failed to verify image rename sync status',
            'error'
          )
          return
        }
      }
    }

    try {
      showLoading('Renaming image...')
      const image = await apiClient.updateImageByUrl(imageData)
      hideLoading()
      showToast('Image updated successfully', 'success')
      void loadImages()
      if (image?.sync_task_id) {
        void pollRenameSyncStatus(image.sync_task_id)
      }
      return image
    } catch (error) {
      hideLoading()
      console.error('Failed to rename image:', error)
      showToast(error.message || 'Failed to rename image', 'error')
      throw error
    }
  }, [loadImages, showLoading, hideLoading, showToast])

  const deleteImage = useCallback(async (id) => {
    try {
      showLoading('Deleting image...')
      await apiClient.deleteImage(id)
      showToast('Image deleted successfully', 'success')
      await loadImages()
    } catch (error) {
      console.error('Failed to delete image:', error)
      showToast(error.message || 'Failed to delete image', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [loadImages, showLoading, hideLoading, showToast])

  const syncFirebaseAndShopify = useCallback(async () => {
    try {
      showLoading('Syncing Firebase and Shopify...')
      await apiClient.syncFirebaseAndShopify()
      showToast('Firebase and Shopify synced successfully', 'success')
      await loadImages()
    } catch (error) {
      console.error('Failed to sync Firebase and Shopify:', error)
      showToast(error.message || 'Failed to sync Firebase and Shopify', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [loadImages, showLoading, hideLoading, showToast])

  return {
    images: filteredImages,
    loading,
    searchTerm,
    setSearchTerm,
    loadImages,
    createImage,
    updateImage,
    renameImageByUrl,
    deleteImage,
    syncFirebaseAndShopify,
  }
}

export default useImages

