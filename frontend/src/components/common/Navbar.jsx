import React from 'react'
import { Navbar as BootstrapNavbar, Nav, NavDropdown, Container } from 'react-bootstrap'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../../contexts/AuthContext'

function Navbar() {
  const location = useLocation()
  const navigate = useNavigate()
  const { currentUser, logout, hasPermission } = useAuth()
  const isSuperAdmin = hasPermission('super_admin')

  const handleLogout = async (e) => {
    e.preventDefault()
    await logout()
  }

  const isActive = (path) => {
    return location.pathname === path
  }

  return (
    <BootstrapNavbar expand="lg" bg="primary" variant="dark">
      <Container fluid>
        <BootstrapNavbar.Brand as={Link} to="/dashboard">
          <i className="bi bi-box-seam me-2"></i>
          Product Manager
        </BootstrapNavbar.Brand>
        
        <BootstrapNavbar.Toggle aria-controls="navbarNav" />
        
        <BootstrapNavbar.Collapse id="navbarNav">
          <Nav className="me-auto">
            <Nav.Link as={Link} to="/dashboard" active={isActive('/dashboard')}>
              <i className="bi bi-house me-1"></i> Dashboard
            </Nav.Link>
            <Nav.Link as={Link} to="/products" active={isActive('/products')}>
              <i className="bi bi-box me-1"></i> Products
            </Nav.Link>
            <Nav.Link as={Link} to="/brands" active={isActive('/brands')}>
              <i className="bi bi-tag me-1"></i> Brands
            </Nav.Link>
            <Nav.Link as={Link} to="/blogs" active={isActive('/blogs')}>
              <i className="bi bi-journal-richtext me-1"></i> Blogs
            </Nav.Link>
            <Nav.Link as={Link} to="/channels" active={isActive('/channels')}>
              <i className="bi bi-shop me-1"></i> Channels
            </Nav.Link>
            <Nav.Link
              as={Link}
              to="/diff-list"
              active={location.pathname === '/diff-list' || location.pathname.startsWith('/diff-list/')}
            >
              <i className="bi bi-list-check me-1"></i> Diff list
            </Nav.Link>
            <Nav.Link as={Link} to="/packs" active={isActive('/packs')}>
              <i className="bi bi-box-seam me-1"></i> Packs
            </Nav.Link>
            <Nav.Link as={Link} to="/gallery" active={isActive('/gallery')}>
              <i className="bi bi-images me-1"></i> Gallery
            </Nav.Link>
            {isSuperAdmin && (
              <Nav.Link as={Link} to="/users" active={isActive('/users')}>
                <i className="bi bi-people me-1"></i> Users
              </Nav.Link>
            )}
            <Nav.Link as={Link} to="/settings" active={isActive('/settings')}>
              <i className="bi bi-gear me-1"></i> Settings
            </Nav.Link>
          </Nav>
          
          <Nav>
            <NavDropdown
              title={
                <>
                  <i className="bi bi-person-circle me-1"></i>
                  {currentUser?.username || 'User'}
                </>
              }
              id="user-dropdown"
            >
              <NavDropdown.Item as={Link} to="/profile">
                <i className="bi bi-person me-2"></i> Profile
              </NavDropdown.Item>
              <NavDropdown.Divider />
              <NavDropdown.Item onClick={handleLogout}>
                <i className="bi bi-box-arrow-right me-2"></i> Logout
              </NavDropdown.Item>
            </NavDropdown>
          </Nav>
        </BootstrapNavbar.Collapse>
      </Container>
    </BootstrapNavbar>
  )
}

export default Navbar

