import React, { Suspense, lazy } from 'react'
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider } from './contexts/AuthContext'
import { AppProvider } from './contexts/AppContext'
import { SettingsProvider } from './contexts/SettingsContext'
import ProtectedRoute from './components/common/ProtectedRoute'
import AdminRoute from './components/common/AdminRoute'
import Navbar from './components/common/Navbar'
import ToastContainer from './components/common/ToastContainer'
import LoadingScreen from './components/common/LoadingScreen'

// Lazy load pages for code splitting
const Login = lazy(() => import('./pages/Login'))
const Dashboard = lazy(() => import('./pages/Dashboard'))
const Products = lazy(() => import('./pages/Products'))
const Users = lazy(() => import('./pages/Users'))
const Brands = lazy(() => import('./pages/Brands'))
const Blogs = lazy(() => import('./pages/Blogs'))
const Channels = lazy(() => import('./pages/Channels'))
const DiffList = lazy(() => import('./pages/DiffList'))
const ChannelDiffDetail = lazy(() => import('./pages/ChannelDiffDetail'))
const Packs = lazy(() => import('./pages/Packs'))
const Gallery = lazy(() => import('./pages/Gallery'))
const Profile = lazy(() => import('./pages/Profile'))
const Settings = lazy(() => import('./pages/Settings'))

// Loading component for Suspense
const PageLoader = () => (
  <div className="d-flex justify-content-center align-items-center" style={{ minHeight: '50vh' }}>
    <div className="spinner-border text-primary" role="status">
      <span className="visually-hidden">Loading...</span>
    </div>
  </div>
)

function App() {
  return (
    <Router>
      <AppProvider>
        <AuthProvider>
          <SettingsProvider>
            <div className="App">
              <Navbar />
              <LoadingScreen />
              <ToastContainer />
              <Suspense fallback={<PageLoader />}>
                <Routes>
                  <Route path="/login" element={<Login />} />
                  <Route
                    path="/dashboard"
                    element={
                      <ProtectedRoute>
                        <Dashboard />
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/products"
                    element={
                      <ProtectedRoute>
                        <Products />
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/users"
                    element={
                      <AdminRoute>
                        <Users />
                      </AdminRoute>
                    }
                  />
                  <Route
                    path="/brands"
                    element={
                      <ProtectedRoute>
                        <Brands />
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/blogs"
                    element={
                      <ProtectedRoute>
                        <Blogs />
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/channels"
                    element={
                      <ProtectedRoute>
                        <Channels />
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/diff-list"
                    element={
                      <ProtectedRoute>
                        <DiffList />
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/diff-list/:channelId"
                    element={
                      <ProtectedRoute>
                        <ChannelDiffDetail />
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/packs"
                    element={
                      <ProtectedRoute>
                        <Packs />
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/gallery"
                    element={
                      <ProtectedRoute>
                        <Gallery />
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/profile"
                    element={
                      <ProtectedRoute>
                        <Profile />
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/settings"
                    element={
                      <ProtectedRoute>
                        <Settings />
                      </ProtectedRoute>
                    }
                  />
                  <Route path="/" element={<Navigate to="/dashboard" replace />} />
                  <Route path="*" element={<Navigate to="/dashboard" replace />} />
                </Routes>
              </Suspense>
            </div>
          </SettingsProvider>
        </AuthProvider>
      </AppProvider>
    </Router>
  )
}

export default App

