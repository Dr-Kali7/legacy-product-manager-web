import { useState, useEffect, useCallback } from 'react'
import apiClient from '../services/api'
import { useApp } from '../contexts/AppContext'

export function useUsers() {
  const { showLoading, hideLoading, showToast } = useApp()
  
  const [users, setUsers] = useState([])
  const [roles, setRoles] = useState([])
  const [currentPage, setCurrentPage] = useState(1)
  const [perPage, setPerPage] = useState(20)
  const [total, setTotal] = useState(0)
  const [filters, setFilters] = useState({})
  const [loading, setLoading] = useState(false)

  const loadRoles = useCallback(async () => {
    try {
      const response = await apiClient.getUserRoles()
      if (response?.roles) {
        setRoles(response.roles)
      }
    } catch (error) {
      console.error('Failed to load roles:', error)
      setRoles([
        { value: 'super_admin', display_name: 'Super Admin' },
        { value: 'viewer', display_name: 'Viewer' },
        { value: 'editor', display_name: 'Editor' },
        { value: 'contributor', display_name: 'Contributor' },
      ])
    }
  }, [])

  const loadUsers = useCallback(async () => {
    try {
      setLoading(true)
      
      const params = {
        page: currentPage,
        per_page: perPage,
        ...filters,
      }
      
      const response = await apiClient.getUsers(params)
      
      if (response && response.users) {
        setUsers(response.users)
        setTotal(response.total || 0)
      }
    } catch (error) {
      console.error('Failed to load users:', error)
      showToast(error.message || 'Failed to load users', 'error')
    } finally {
      setLoading(false)
    }
  }, [currentPage, perPage, filters, showToast])

  useEffect(() => {
    loadRoles()
  }, [loadRoles])

  useEffect(() => {
    loadUsers()
  }, [loadUsers])

  const createUser = useCallback(async (userData) => {
    try {
      showLoading('Creating user...')
      const user = await apiClient.createUser(userData)
      showToast('User created successfully', 'success')
      await loadUsers()
      return user
    } catch (error) {
      console.error('Failed to create user:', error)
      showToast(error.message || 'Failed to create user', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [loadUsers, showLoading, hideLoading, showToast])

  const updateUser = useCallback(async (id, userData) => {
    try {
      showLoading('Updating user...')
      const user = await apiClient.updateUser(id, userData)
      showToast('User updated successfully', 'success')
      await loadUsers()
      return user
    } catch (error) {
      console.error('Failed to update user:', error)
      showToast(error.message || 'Failed to update user', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [loadUsers, showLoading, hideLoading, showToast])

  const deleteUser = useCallback(async (id) => {
    try {
      showLoading('Deleting user...')
      await apiClient.deleteUser(id)
      showToast('User deleted successfully', 'success')
      await loadUsers()
    } catch (error) {
      console.error('Failed to delete user:', error)
      showToast(error.message || 'Failed to delete user', 'error')
      throw error
    } finally {
      hideLoading()
    }
  }, [loadUsers, showLoading, hideLoading, showToast])

  const getRoleDisplayName = useCallback((roleValue) => {
    const role = roles.find(r => r.value === roleValue)
    return role?.display_name || roleValue.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())
  }, [roles])

  return {
    users,
    roles,
    currentPage,
    setCurrentPage,
    perPage,
    total,
    filters,
    setFilters,
    loading,
    loadUsers,
    createUser,
    updateUser,
    deleteUser,
    getRoleDisplayName,
  }
}

export default useUsers

