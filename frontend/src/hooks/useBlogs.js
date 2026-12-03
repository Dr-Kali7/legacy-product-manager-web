import { useState, useEffect, useCallback } from 'react'
import apiClient from '../services/api'
import { useApp } from '../contexts/AppContext'

export function useBlogs() {
  const { showLoading, hideLoading, showToast } = useApp()

  const [blogs, setBlogs] = useState([])
  const [loading, setLoading] = useState(false)

  const loadBlogs = useCallback(async () => {
    try {
      setLoading(true)
      const response = await apiClient.getBlogs()
      if (response?.blogs) {
        setBlogs(response.blogs)
      }
    } catch (error) {
      console.error('Failed to load blogs:', error)
      showToast(error.message || 'Failed to load blogs', 'error')
    } finally {
      setLoading(false)
    }
  }, [showToast])

  useEffect(() => {
    loadBlogs()
  }, [loadBlogs])

  const createBlog = useCallback(async (blogData) => {
    try {
      showLoading('Creating blog...')
      const blog = await apiClient.createBlog(blogData)
      showToast('Blog created successfully', 'success')
      await loadBlogs()
      return blog
    } catch (error) {
      console.error('Failed to create blog:', error)
      showToast(error.message || 'Failed to create blog', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [hideLoading, loadBlogs, showLoading, showToast])

  const updateBlog = useCallback(async (id, blogData) => {
    try {
      showLoading('Updating blog...')
      const blog = await apiClient.updateBlog(id, blogData)
      showToast('Blog updated successfully', 'success')
      await loadBlogs()
      return blog
    } catch (error) {
      console.error('Failed to update blog:', error)
      showToast(error.message || 'Failed to update blog', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [hideLoading, loadBlogs, showLoading, showToast])

  const deleteBlog = useCallback(async (id) => {
    try {
      showLoading('Deleting blog...')
      await apiClient.deleteBlog(id)
      showToast('Blog deleted successfully', 'success')
      await loadBlogs()
    } catch (error) {
      console.error('Failed to delete blog:', error)
      showToast(error.message || 'Failed to delete blog', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [hideLoading, loadBlogs, showLoading, showToast])

  const syncBlog = useCallback(async (id, payload) => {
    try {
      showLoading('Syncing blog to Shopify...')
      const blog = await apiClient.syncBlog(id, payload)
      const syncEntries = Object.values(blog?.sync_map || {})
      const failedEntries = syncEntries.filter((entry) => entry?.status === 'failed')
      const createdEntries = syncEntries.filter((entry) => entry?.status === 'created')
      const updatedEntries = syncEntries.filter((entry) => entry?.status === 'updated')

      if (failedEntries.length === syncEntries.length && syncEntries.length > 0) {
        showToast('Blog sync failed', 'error')
      } else if (failedEntries.length > 0) {
        showToast(
          `Blog sync completed with ${failedEntries.length} failure(s)`,
          'warning',
        )
      } else if (createdEntries.length > 0 || updatedEntries.length > 0) {
        showToast('Blog synced successfully', 'success')
      } else {
        showToast('Blog sync completed', 'success')
      }
      await loadBlogs()
      return blog
    } catch (error) {
      console.error('Failed to sync blog:', error)
      showToast(error.message || 'Failed to sync blog', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [hideLoading, loadBlogs, showLoading, showToast])

  const translateBlog = useCallback(async (id, payload) => {
    try {
      showLoading('Translating blog...')
      const blog = await apiClient.translateBlog(id, payload)
      showToast('Blog translated successfully', 'success')
      await loadBlogs()
      return blog
    } catch (error) {
      console.error('Failed to translate blog:', error)
      showToast(error.message || 'Failed to translate blog', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [hideLoading, loadBlogs, showLoading, showToast])

  return {
    blogs,
    loading,
    loadBlogs,
    createBlog,
    updateBlog,
    deleteBlog,
    syncBlog,
    translateBlog,
  }
}

export default useBlogs

