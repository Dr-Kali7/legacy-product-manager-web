import React from 'react'
import { Toast } from 'react-bootstrap'
import { useApp } from '../../contexts/AppContext'
import { getToastIcon, getToastBackgroundClass, getToastTitle } from '../../utils/helpers'

function ToastContainer() {
  const { toasts, removeToast } = useApp()

  return (
    <div className="toast-container position-fixed bottom-0 end-0 p-3" style={{ zIndex: 1055 }}>
      {toasts.map((toast) => (
        <Toast
          key={toast.id}
          onClose={() => removeToast(toast.id)}
          show={true}
          delay={toast.duration || 5000}
          autohide
          className={getToastBackgroundClass(toast.type)}
        >
          <Toast.Header>
            <i className={`bi bi-${getToastIcon(toast.type)} me-2`}></i>
            <strong className="me-auto">{getToastTitle(toast.type)}</strong>
          </Toast.Header>
          <Toast.Body style={{ userSelect: 'text' }}>{toast.message}</Toast.Body>
        </Toast>
      ))}
    </div>
  )
}

export default ToastContainer

