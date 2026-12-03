import React, { createContext, useContext, useState, useEffect, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { GoogleAuthProvider, signInWithPopup, signOut } from 'firebase/auth'
import { getFirebaseAuth, initFirebase } from '../services/firebase'
import apiClient from '../services/api'
import { useApp } from './AppContext'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [currentUser, setCurrentUser] = useState(null)
  const [isAuthenticated, setIsAuthenticated] = useState(false)
  const [isInitialized, setIsInitialized] = useState(false)
  const [firebaseAuth, setFirebaseAuth] = useState(null)
  const navigate = useNavigate()
  const { showLoading, hideLoading, showToast } = useApp()

  useEffect(() => {
    const { auth } = initFirebase()
    setFirebaseAuth(auth)

    apiClient.setUnauthorizedHandler(() => {
      apiClient.clearToken()
      setCurrentUser(null)
      setIsAuthenticated(false)
      setIsInitialized(true)
      hideLoading()
      navigate('/login')
    })

    const token = localStorage.getItem('auth_token')
    if (token) {
      validateToken()
    } else {
      setIsInitialized(true)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []) // Only run once on mount

  const validateToken = useCallback(async () => {
    try {
      const user = await apiClient.getCurrentUser()
      setCurrentUser(user)
      setIsAuthenticated(true)
      setIsInitialized(true)
    } catch (error) {
      console.error('Token validation failed:', error)
      logout()
    }
  }, [])

  const loginWithGoogle = useCallback(async () => {
    try {
      if (!firebaseAuth) {
        const { auth } = initFirebase()
        if (!auth) {
          showToast('Authentication service is not configured. Please contact administrator.', 'error')
          return
        }
        setFirebaseAuth(auth)
      }

      showLoading('Signing in with Google...')

      const provider = new GoogleAuthProvider()
      provider.addScope('email')
      provider.addScope('profile')

      const result = await signInWithPopup(firebaseAuth, provider)
      const user = result.user

      const idToken = await user.getIdToken()

      // Send token to backend for verification and JWT generation
      const response = await apiClient.loginWithGoogle(idToken)

      apiClient.setToken(response.access_token)
      setCurrentUser(response.user)
      setIsAuthenticated(true)
      setIsInitialized(true)

      showToast('Login successful!', 'success')

      navigate('/dashboard')
    } catch (error) {
      console.error('Google login failed:', error)
      if (error.code === 'auth/popup-closed-by-user') {
        showToast('Login cancelled', 'info')
      } else if (error.code === 'auth/unauthorized-domain') {
        showToast('This domain is not authorized. Please add it to Firebase Console.', 'error')
      } else {
        showToast(error.message || 'Google login failed', 'error')
      }
    } finally {
      hideLoading()
    }
  }, [firebaseAuth, navigate, showLoading, hideLoading, showToast])

  const logout = useCallback(async () => {
    try {
      if (firebaseAuth) {
        await signOut(firebaseAuth)
      }
    } catch (error) {
      console.error('Error signing out from Firebase:', error)
    }

    apiClient.clearToken()
    setCurrentUser(null)
    setIsAuthenticated(false)
    navigate('/login')
    showToast('Logged out successfully', 'info')
  }, [firebaseAuth, navigate, showToast])

  // Roles: super_admin (anything), editor (view + add/create), viewer (view-only), contributor (content only)
  const hasPermission = useCallback((permission) => {
    if (!isAuthenticated || !currentUser) {
      return false
    }

    const userRole = currentUser.role

    switch (permission) {
      case 'super_admin':
        return userRole === 'super_admin'
      case 'editor':
        return userRole === 'editor'
      case 'viewer':
        return userRole === 'viewer'
      case 'contributor':
        return userRole === 'contributor'
      case 'admin':
        // Legacy - treat as super_admin
        return userRole === 'admin' || userRole === 'super_admin'
      default:
        return false
    }
  }, [isAuthenticated, currentUser])

  const loadDashboardData = useCallback(async () => {
    try {
      const dashboardData = await apiClient.getDashboard()
      return dashboardData
    } catch (error) {
      console.error('Failed to load dashboard data:', error)
      showToast(error.message || 'Failed to load dashboard data', 'error')
      throw error
    }
  }, [showToast])

  const value = {
    currentUser,
    isAuthenticated,
    isInitialized,
    loginWithGoogle,
    logout,
    hasPermission,
    loadDashboardData,
    validateToken,
  }

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth must be used within AuthProvider')
  }
  return context
}

