import React, { useEffect } from 'react'
import { Container, Button, Card } from 'react-bootstrap'
import { useAuth } from '../contexts/AuthContext'
import { useApp } from '../contexts/AppContext'
import { useNavigate } from 'react-router-dom'

function Login() {
  const { isAuthenticated, loginWithGoogle, isInitialized } = useAuth()
  const { showLoading, hideLoading } = useApp()
  const navigate = useNavigate()

  useEffect(() => {
    if (isInitialized && isAuthenticated) {
      navigate('/dashboard', { replace: true })
    }
  }, [isAuthenticated, isInitialized, navigate])

  const handleGoogleLogin = async () => {
    try {
      await loginWithGoogle()
    } catch (error) {
      console.error('Login error:', error)
    }
  }

  if (!isInitialized) {
    return (
      <div className="d-flex justify-content-center align-items-center" style={{ minHeight: '100vh' }}>
        <div className="spinner-border text-primary" role="status">
          <span className="visually-hidden">Loading...</span>
        </div>
      </div>
    )
  }

  return (
    <div className="d-flex justify-content-center align-items-center login-page-bg" style={{ minHeight: '100vh' }}>
      <Container className="d-flex justify-content-center">
        <Card style={{ width: '100%', maxWidth: '400px' }}>
          <Card.Body className="p-5">
            <div className="text-center mb-4">
              <i className="bi bi-box-seam text-primary" style={{ fontSize: '3rem' }}></i>
              <h2 className="mt-3 mb-1">Product Manager</h2>
              <p className="text-muted">Sign in to continue</p>
            </div>

            <Button
              id="google-signin-btn"
              variant="outline-primary"
              className="w-100 mb-3"
              onClick={handleGoogleLogin}
              size="lg"
            >
              <i className="bi bi-google me-2"></i>
              Sign in with Google
            </Button>

            <div className="text-center mt-4">
              <small className="text-muted">
                By signing in, you agree to our terms of service
              </small>
            </div>
          </Card.Body>
        </Card>
      </Container>
    </div>
  )
}

export default Login

