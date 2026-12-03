import React, { useState, useEffect } from 'react'
import { Container, Row, Col, Card, Form, Button, Badge } from 'react-bootstrap'
import apiClient from '../services/api'
import { useAuth } from '../contexts/AuthContext'
import { useApp } from '../contexts/AppContext'
import { formatDate } from '../utils/helpers'

function Profile() {
  const { currentUser } = useAuth()
  const { showLoading, hideLoading, showToast } = useApp()
  const [profile, setProfile] = useState(null)
  const [loading, setLoading] = useState(true)
  const [formData, setFormData] = useState({
    email: '',
    full_name: '',
  })
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    loadProfile()
  }, [])

  const loadProfile = async () => {
    try {
      setLoading(true)
      const data = await apiClient.getMyProfile()
      setProfile(data)
      setFormData({
        email: data.email || '',
        full_name: data.full_name || '',
      })
    } catch (error) {
      console.error('Failed to load profile:', error)
      showToast(error.message || 'Failed to load profile', 'error')
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    try {
      setSaving(true)
      const updated = await apiClient.updateMyProfile(formData)
      setProfile(updated)
      showToast('Profile updated successfully!', 'success')
    } catch (error) {
      console.error('Failed to update profile:', error)
      showToast(error.message || 'Failed to update profile', 'error')
    } finally {
      setSaving(false)
    }
  }

  const getRoleDisplayName = (role) => {
    return role ? role.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase()) : ''
  }

  if (loading) {
    return (
      <Container fluid className="mt-3">
        <div className="text-center py-5">
          <div className="spinner-border text-primary" role="status">
            <span className="visually-hidden">Loading...</span>
          </div>
        </div>
      </Container>
    )
  }

  return (
    <Container fluid className="mt-3">
      <Row>
        <Col xs={12}>
          <h2>
            <i className="bi bi-person me-2"></i>
            Profile
          </h2>
        </Col>
      </Row>

      <Row>
        <Col md={8}>
          <Card>
            <Card.Header>
              <h5 className="mb-0">Profile Information</h5>
            </Card.Header>
            <Card.Body>
              <Form onSubmit={handleSubmit}>
                <Form.Group className="mb-3">
                  <Form.Label>Username</Form.Label>
                  <Form.Control
                    type="text"
                    value={profile?.username || ''}
                    disabled
                  />
                  <Form.Text className="text-muted">
                    Username cannot be changed
                  </Form.Text>
                </Form.Group>

                <Form.Group className="mb-3">
                  <Form.Label>Email</Form.Label>
                  <Form.Control
                    type="email"
                    value={formData.email}
                    onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                    required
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
                  <Form.Label>Role</Form.Label>
                  <Form.Control
                    type="text"
                    value={getRoleDisplayName(profile?.role)}
                    disabled
                  />
                </Form.Group>

                <Button variant="primary" type="submit" disabled={saving}>
                  {saving ? 'Updating...' : 'Update Profile'}
                </Button>
              </Form>
            </Card.Body>
          </Card>
        </Col>

        <Col md={4}>
          <Card>
            <Card.Header>
              <h5 className="mb-0">Account Status</h5>
            </Card.Header>
            <Card.Body>
              <div className="mb-3">
                <strong>Status:</strong>{' '}
                <Badge bg={profile?.is_active ? 'success' : 'danger'}>
                  {profile?.is_active ? 'Active' : 'Inactive'}
                </Badge>
              </div>
              <div className="mb-3">
                <strong>Created:</strong>{' '}
                <span>{formatDate(profile?.created_at)}</span>
              </div>
              <div>
                <strong>Last Login:</strong>{' '}
                <span>{formatDate(profile?.last_login) || 'Never'}</span>
              </div>
            </Card.Body>
          </Card>
        </Col>
      </Row>
    </Container>
  )
}

export default Profile
