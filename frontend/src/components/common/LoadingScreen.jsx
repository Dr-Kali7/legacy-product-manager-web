import React from 'react'
import { useApp } from '../../contexts/AppContext'

function LoadingScreen() {
  const { loading, loadingMessage } = useApp()

  if (!loading) return null

  return (
    <div className="loading-screen d-flex flex-column justify-content-center align-items-center bg-body-secondary bg-opacity-90" style={{
      position: 'fixed',
      top: 0,
      left: 0,
      width: '100%',
      height: '100%',
      zIndex: 9999,
    }}>
      <div className="spinner-border text-primary" role="status">
        <span className="visually-hidden">Loading...</span>
      </div>
      <p className="mt-3 loading-message">{loadingMessage}</p>
    </div>
  )
}

export default LoadingScreen

