import React, { useEffect, useRef } from 'react'
import { Navigate } from 'react-router-dom'
import { useAuth } from '../../contexts/AuthContext'
import { useApp } from '../../contexts/AppContext'

function AdminRoute({ children }) {
  const { isAuthenticated, isInitialized, hasPermission } = useAuth()
  const { showToast } = useApp()
  const toastShownRef = useRef(false)

  const isSuperAdmin = hasPermission('super_admin')

  // Show toast in useEffect to avoid duplicate toasts during render
  useEffect(() => {
    if (isInitialized && isAuthenticated && !isSuperAdmin && !toastShownRef.current) {
      toastShownRef.current = true
      showToast('Access denied. Super admin required.', 'error')
    }
  }, [isInitialized, isAuthenticated, isSuperAdmin, showToast])

  if (!isInitialized) {
    return (
      <div className="d-flex justify-content-center align-items-center" style={{ minHeight: '100vh' }}>
        <div className="spinner-border text-primary" role="status">
          <span className="visually-hidden">Loading...</span>
        </div>
      </div>
    )
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />
  }

  if (!isSuperAdmin) {
    return <Navigate to="/dashboard" replace />
  }

  return children
}

export default AdminRoute

