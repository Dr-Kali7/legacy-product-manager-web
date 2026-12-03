import React, { useState, useEffect } from 'react'
import { Container, Row, Col, Button, Card, Table, Badge, Modal, Form, Pagination } from 'react-bootstrap'
import useUsers from '../hooks/useUsers'
import { useApp } from '../contexts/AppContext'
import apiClient from '../services/api'
import { formatDate } from '../utils/helpers'

function Users() {
  const { showToast } = useApp()
  const {
    users,
    roles,
    currentPage,
    setCurrentPage,
    perPage,
    total,
    filters,
    setFilters,
    loading,
    createUser,
    updateUser,
    deleteUser,
    getRoleDisplayName,
  } = useUsers()

  const [showModal, setShowModal] = useState(false)
  const [editingUser, setEditingUser] = useState(null)
  const [formData, setFormData] = useState({
    email: '',
    username: '',
    full_name: '',
    role: 'viewer',
    is_active: true,
  })
  const [roleFilter, setRoleFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [searchTerm, setSearchTerm] = useState('')
  const [userStats, setUserStats] = useState(null)
  const [loadingStats, setLoadingStats] = useState(false)

  const totalPages = Math.ceil(total / perPage)
  const startItem = (currentPage - 1) * perPage + 1
  const endItem = Math.min(currentPage * perPage, total)

  useEffect(() => {
    const loadStats = async () => {
      try {
        setLoadingStats(true)
        const stats = await apiClient.getUserStats()
        setUserStats(stats)
      } catch (error) {
        console.error('Failed to load user stats:', error)
        // Don't show error toast for stats as it's not critical
      } finally {
        setLoadingStats(false)
      }
    }
    loadStats()
  }, [])

  useEffect(() => {
    const newFilters = {}
    if (roleFilter) {
      newFilters.role = roleFilter
    }
    if (statusFilter !== '') {
      newFilters.is_active = statusFilter === 'true'
    }
    if (searchTerm) {
      newFilters.search = searchTerm
    }
    setFilters(newFilters)
    setCurrentPage(1)
  }, [roleFilter, statusFilter, searchTerm, setFilters, setCurrentPage])

  const handleEdit = (user) => {
    setEditingUser(user)
    setFormData({
      email: user.email || '',
      username: user.username || '',
      full_name: user.full_name || '',
      role: user.role || 'viewer',
      is_active: user.is_active !== false,
    })
    setShowModal(true)
  }

  const handleAdd = () => {
    setEditingUser(null)
    setFormData({
      email: '',
      username: '',
      full_name: '',
      role: 'viewer',
      is_active: true,
    })
    setShowModal(true)
  }

  const handleDelete = async (user) => {
    if (window.confirm(`Are you sure you want to delete user ${user.username || user.email}?`)) {
      try {
        await deleteUser(user.id)
      } catch (error) {
        // Error already handled in hook
      }
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    try {
      if (editingUser) {
        await updateUser(editingUser.id, formData)
      } else {
        await createUser(formData)
      }
      setShowModal(false)
      try {
        const stats = await apiClient.getUserStats()
        setUserStats(stats)
      } catch (error) {
        // Ignore stats error
      }
    } catch (error) {
      // Error already handled in hook
    }
  }

  const getRoleBadgeClass = (role) => {
    const classes = {
      'super_admin': 'bg-danger',
      'viewer': 'bg-info',
      'editor': 'bg-warning',
      'contributor': 'bg-success',
    }
    return classes[role] || 'bg-secondary'
  }

  // Helper to convert snake_case or camelCase to "Title Case"
  const makeFriendlyLabel = (key) => {
    return key
      .replace(/_/g, ' ')
      .replace(/([a-z0-9])([A-Z])/g, '$1 $2')
      .replace(/\b\w/g, l => l.toUpperCase())
  }

  return (
    <Container fluid className="mt-3">
      <Row>
        <Col xs={12}>
          <div className="d-flex justify-content-between align-items-center mb-3">
            <div>
              <h2>
                <i className="bi bi-people me-2"></i>
                User Management
              </h2>
              <p className="text-muted">Manage system users and permissions</p>
            </div>
            <Button variant="primary" onClick={handleAdd}>
              <i className="bi bi-person-plus me-1"></i>
              Add User
            </Button>
          </div>
        </Col>
      </Row>

      {/* User Statistics */}
      <Row className="mb-3">
        <Col xs={12}>
          <Card>
            <Card.Body>
              {loadingStats ? (
                <div className="row">
                  {[1, 2, 3, 4, 5].map((i) => (
                    <div key={i} className="col-md-2">
                      <div className="stat-card">
                        <div className="stat-number">
                          <div className="spinner-border spinner-border-sm text-primary" role="status"></div>
                        </div>
                        <div className="stat-label">Loading...</div>
                      </div>
                    </div>
                  ))}
                </div>
              ) : userStats ? (
                <div className="row">
                  {Object.entries(userStats)
                    .filter(([key]) => key !== 'last_updated')
                    .map(([key, value]) => (
                      <div key={key} className="col-md-2">
                        <div className="stat-card">
                          <div className="stat-number">{value}</div>
                          <div className="stat-label">{makeFriendlyLabel(key)}</div>
                        </div>
                      </div>
                    ))}
                  {userStats.last_updated && (
                    <div className="col-md-4">
                      <div className="stat-card">
                        <div className="stat-label">Last Updated</div>
                        <div className="stat-text">{new Date(userStats.last_updated).toLocaleString()}</div>
                      </div>
                    </div>
                  )}
                </div>
              ) : null}
            </Card.Body>
          </Card>
        </Col>
      </Row>

      {/* User Filters */}
      <Row className="mb-3">
        <Col xs={12}>
          <Card>
            <Card.Body>
              <Row>
                <Col md={4}>
                  <Form.Group className="mb-3">
                    <Form.Label>Search Users</Form.Label>
                    <Form.Control
                      type="text"
                      placeholder="Search by username or full name"
                      value={searchTerm}
                      onChange={(e) => setSearchTerm(e.target.value)}
                    />
                  </Form.Group>
                </Col>
                <Col md={3}>
                  <Form.Group className="mb-3">
                    <Form.Label>Role</Form.Label>
                    <Form.Select
                      value={roleFilter}
                      onChange={(e) => setRoleFilter(e.target.value)}
                    >
                      <option value="">All Roles</option>
                      {roles.map((role) => (
                        <option key={role.value} value={role.value}>
                          {role.display_name}
                        </option>
                      ))}
                    </Form.Select>
                  </Form.Group>
                </Col>
                <Col md={3}>
                  <Form.Group className="mb-3">
                    <Form.Label>Status</Form.Label>
                    <Form.Select
                      value={statusFilter}
                      onChange={(e) => setStatusFilter(e.target.value)}
                    >
                      <option value="">All Status</option>
                      <option value="true">Active</option>
                      <option value="false">Inactive</option>
                    </Form.Select>
                  </Form.Group>
                </Col>
                <Col md={2}>
                  <Form.Group className="mb-3">
                    <Form.Label>&nbsp;</Form.Label>
                    <Button
                      variant="outline-secondary"
                      className="w-100"
                      onClick={() => {
                        setSearchTerm('')
                        setRoleFilter('')
                        setStatusFilter('')
                      }}
                    >
                      <i className="bi bi-x-circle me-1"></i>
                      Clear
                    </Button>
                  </Form.Group>
                </Col>
              </Row>
            </Card.Body>
          </Card>
        </Col>
      </Row>

      {/* Users Table */}
      <Row>
        <Col xs={12}>
          <Card>
            <Card.Body>
              {loading ? (
                <div className="text-center py-5">
                  <div className="spinner-border text-primary" role="status">
                    <span className="visually-hidden">Loading...</span>
                  </div>
                </div>
              ) : (
                <>
                  <div className="table-responsive">
                    <Table striped hover id="users-table">
                      <thead>
                        <tr>
                          <th>Username</th>
                          <th>Email</th>
                          <th>Full Name</th>
                          <th>Role</th>
                          <th>Status</th>
                          <th>Created</th>
                          <th>Last Login</th>
                          <th>Actions</th>
                        </tr>
                      </thead>
                      <tbody>
                        {users.length === 0 ? (
                          <tr>
                            <td colSpan="8" className="text-center py-4">
                              <div className="empty-state">
                                <i className="bi bi-people" style={{ fontSize: '3rem', color: 'var(--bs-secondary-color)' }}></i>
                                <p className="text-muted mb-0 mt-2">No users found</p>
                              </div>
                            </td>
                          </tr>
                        ) : (
                          users.map((user) => (
                            <tr 
                              key={user.id}
                              onClick={() => handleEdit(user)}
                              style={{ cursor: 'pointer' }}
                            >
                              <td>
                                <div className="d-flex align-items-center">
                                  <div className="me-2">
                                    <i className="bi bi-person-circle" style={{ fontSize: '1.5rem', color: 'var(--bs-secondary-color)' }}></i>
                                  </div>
                                  <div>
                                    <strong>{user.username || 'N/A'}</strong>
                                  </div>
                                </div>
                              </td>
                              <td>{user.email || 'N/A'}</td>
                              <td>{user.full_name || '-'}</td>
                              <td>
                                <Badge className={getRoleBadgeClass(user.role)}>
                                  {getRoleDisplayName(user.role)}
                                </Badge>
                              </td>
                              <td>
                                <Badge bg={user.is_active ? 'success' : 'secondary'}>
                                  {user.is_active ? 'Active' : 'Inactive'}
                                </Badge>
                              </td>
                              <td>{user.created_at ? formatDate(user.created_at) : 'N/A'}</td>
                              <td>{user.last_login ? formatDate(user.last_login) : 'Never'}</td>
                              <td>
                                <div className="d-flex gap-1">
                                  <Button
                                    variant="outline-primary"
                                    size="sm"
                                    onClick={(e) => {
                                      e.stopPropagation()
                                      handleEdit(user)
                                    }}
                                  >
                                    <i className="bi bi-pencil"></i>
                                  </Button>
                                  <Button
                                    variant="outline-danger"
                                    size="sm"
                                    onClick={(e) => {
                                      e.stopPropagation()
                                      handleDelete(user)
                                    }}
                                  >
                                    <i className="bi bi-trash"></i>
                                  </Button>
                                </div>
                              </td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </Table>
                  </div>

                  {/* Pagination Info */}
                  {total > 0 && (
                    <div className="d-flex justify-content-between align-items-center mb-3">
                      <div className="text-muted">
                        Showing {startItem} to {endItem} of {total} users
                      </div>
                    </div>
                  )}

                  {/* Pagination */}
                  {totalPages > 1 && (
                    <Pagination className="justify-content-center">
                      <Pagination.Prev
                        disabled={currentPage === 1}
                        onClick={() => setCurrentPage(currentPage - 1)}
                      />
                      {Array.from({ length: totalPages }, (_, i) => i + 1).map((page) => (
                        <Pagination.Item
                          key={page}
                          active={page === currentPage}
                          onClick={() => setCurrentPage(page)}
                        >
                          {page}
                        </Pagination.Item>
                      ))}
                      <Pagination.Next
                        disabled={currentPage === totalPages}
                        onClick={() => setCurrentPage(currentPage + 1)}
                      />
                    </Pagination>
                  )}
                </>
              )}
            </Card.Body>
          </Card>
        </Col>
      </Row>

      {/* Add/Edit User Modal */}
      <Modal show={showModal} onHide={() => setShowModal(false)}>
        <Modal.Header closeButton>
          <Modal.Title>{editingUser ? 'Edit User' : 'Add User'}</Modal.Title>
        </Modal.Header>
        <Form onSubmit={handleSubmit}>
          <Modal.Body>
            <Form.Group className="mb-3">
              <Form.Label>Email</Form.Label>
              <Form.Control
                type="email"
                value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })}
              />
              <Form.Text className="text-muted">Optional - leave blank if not needed</Form.Text>
            </Form.Group>
            <Form.Group className="mb-3">
              <Form.Label>Username <span className="text-danger">*</span></Form.Label>
              <Form.Control
                type="text"
                value={formData.username}
                onChange={(e) => setFormData({ ...formData, username: e.target.value })}
                required
                minLength={3}
                maxLength={50}
              />
            </Form.Group>
            <Form.Group className="mb-3">
              <Form.Label>Full Name</Form.Label>
              <Form.Control
                type="text"
                value={formData.full_name}
                onChange={(e) => setFormData({ ...formData, full_name: e.target.value })}
              />
            </Form.Group>
            <Form.Group className="mb-3">
              <Form.Label>Role <span className="text-danger">*</span></Form.Label>
              <Form.Select
                value={formData.role}
                onChange={(e) => setFormData({ ...formData, role: e.target.value })}
                required
              >
                {roles.map((role) => (
                  <option key={role.value} value={role.value}>
                    {role.display_name}
                  </option>
                ))}
              </Form.Select>
            </Form.Group>
            <Form.Group className="mb-3">
              <Form.Check
                type="checkbox"
                label="Active User"
                checked={formData.is_active}
                onChange={(e) => setFormData({ ...formData, is_active: e.target.checked })}
              />
            </Form.Group>
          </Modal.Body>
          <Modal.Footer>
            <Button variant="secondary" onClick={() => setShowModal(false)}>
              Cancel
            </Button>
            <Button variant="primary" type="submit">
              {editingUser ? 'Update' : 'Create'} User
            </Button>
          </Modal.Footer>
        </Form>
      </Modal>
    </Container>
  )
}

export default Users
