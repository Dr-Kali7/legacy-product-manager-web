import React, { useEffect, useState } from 'react'
import { Alert, Badge, Button, Card, Col, Form, Row, Table } from 'react-bootstrap'
import apiClient from '../../services/api'
import { useApp } from '../../contexts/AppContext'

const emptyForm = {
  api_key_name: '',
  notes: '',
}

function ExternalAccessSettings() {
  const { showToast } = useApp()

  const [keys, setKeys] = useState([])
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [formData, setFormData] = useState(emptyForm)
  const [revealedKey, setRevealedKey] = useState(null)

  const docsUrl = (() => {
    const { protocol, hostname, port } = window.location

    if (hostname === 'localhost' || hostname === '127.0.0.1') {
      return `${protocol}//${hostname}:8000/api/external-access/docs`
    }

    const origin = port ? `${protocol}//${hostname}` : window.location.origin
    return `${origin}/api/external-access/docs`
  })()

  const referenceUrl = docsUrl.replace('/docs', '/reference')

  const openDocs = () => {
    window.open(docsUrl, '_blank', 'noopener,noreferrer')
  }

  const openReference = () => {
    window.open(referenceUrl, '_blank', 'noopener,noreferrer')
  }

  const loadKeys = async () => {
    try {
      setLoading(true)
      const response = await apiClient.getExternalAccessKeys()
      setKeys(response?.keys || [])
    } catch (error) {
      console.error('Failed to load external access keys:', error)
      showToast(error.message || 'Failed to load external access keys', 'error')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadKeys()
  }, [])

  const copyToClipboard = async (value, successMessage) => {
    try {
      await navigator.clipboard.writeText(value)
      showToast(successMessage, 'success')
    } catch (error) {
      console.error('Clipboard copy failed:', error)
      showToast('Failed to copy to clipboard', 'error')
    }
  }

  const handleCreate = async (event) => {
    event.preventDefault()

    try {
      setSaving(true)
      const response = await apiClient.createExternalAccessKey(formData)
      setRevealedKey(response)
      setFormData(emptyForm)
      showToast('External access API key created successfully', 'success')
      await loadKeys()
    } catch (error) {
      console.error('Failed to create external access key:', error)
      showToast(error.message || 'Failed to create external access key', 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleToggleActive = async (key) => {
    try {
      await apiClient.updateExternalAccessKey(key.id, { is_active: !key.is_active })
      showToast(
        key.is_active ? 'API key disabled successfully' : 'API key enabled successfully',
        'success'
      )
      await loadKeys()
    } catch (error) {
      console.error('Failed to update external access key:', error)
      showToast(error.message || 'Failed to update API key', 'error')
    }
  }

  const handleRecreate = async (key) => {
    if (!window.confirm(`Recreate API key for "${key.api_key_name}"? The old key will stop working immediately.`)) {
      return
    }

    try {
      const response = await apiClient.recreateExternalAccessKey(key.id)
      setRevealedKey(response)
      showToast('API key recreated successfully', 'success')
      await loadKeys()
    } catch (error) {
      console.error('Failed to recreate external access key:', error)
      showToast(error.message || 'Failed to recreate API key', 'error')
    }
  }

  const handleDelete = async (key) => {
    if (!window.confirm(`Delete API key for "${key.api_key_name}"? This cannot be undone.`)) {
      return
    }

    try {
      await apiClient.deleteExternalAccessKey(key.id)
      if (revealedKey?.key?.id === key.id) {
        setRevealedKey(null)
      }
      showToast('API key deleted successfully', 'success')
      await loadKeys()
    } catch (error) {
      console.error('Failed to delete external access key:', error)
      showToast(error.message || 'Failed to delete API key', 'error')
    }
  }

  return (
    <div className="mt-3">
      <Row className="g-3">
        <Col xl={4}>
          <Card>
            <Card.Header>
              <h5 className="mb-0">
                <i className="bi bi-key me-2"></i>
                Create External Access Key
              </h5>
            </Card.Header>
            <Card.Body>
              <Form onSubmit={handleCreate}>
                <Form.Group className="mb-3">
                  <Form.Label>API Key Name</Form.Label>
                  <Form.Control
                    value={formData.api_key_name}
                    onChange={(event) =>
                      setFormData((prev) => ({ ...prev, api_key_name: event.target.value }))
                    }
                    placeholder="API key name"
                    required
                  />
                </Form.Group>
                <Form.Group className="mb-3">
                  <Form.Label>Notes</Form.Label>
                  <Form.Control
                    as="textarea"
                    rows={3}
                    value={formData.notes}
                    onChange={(event) =>
                      setFormData((prev) => ({ ...prev, notes: event.target.value }))
                    }
                    placeholder="Optional internal notes"
                  />
                </Form.Group>
                <div className="d-grid gap-2">
                  <Button type="submit" variant="primary" disabled={saving}>
                    {saving ? 'Creating...' : 'Create API Key'}
                  </Button>
                  <Button type="button" variant="outline-secondary" onClick={openDocs}>
                    Open Docs
                  </Button>
                  <Button type="button" variant="outline-info" onClick={openReference}>
                    Open API Reference
                  </Button>
                </div>
              </Form>
            </Card.Body>
          </Card>
        </Col>

        <Col xl={8}>
          {revealedKey && (
            <Alert variant="warning">
              <div className="d-flex justify-content-between align-items-start gap-3">
                <div>
                  <div className="fw-semibold mb-1">Save this API key now</div>
                  <div className="small text-muted mb-2">
                    This raw key is only shown once. Share it together with the docs URL.
                  </div>
                  <div className="font-monospace small">{revealedKey.api_key}</div>
                </div>
                <div className="d-flex flex-column gap-2">
                  <Button
                    size="sm"
                    variant="outline-dark"
                    onClick={() => copyToClipboard(revealedKey.api_key, 'API key copied successfully')}
                  >
                    Copy Key
                  </Button>
                  <Button
                    size="sm"
                    variant="outline-secondary"
                    onClick={openDocs}
                  >
                    Open Docs
                  </Button>
                  <Button
                    size="sm"
                    variant="outline-info"
                    onClick={openReference}
                  >
                    Open API Reference
                  </Button>
                </div>
              </div>
            </Alert>
          )}

          <Card>
            <Card.Header className="d-flex justify-content-between align-items-center">
              <h5 className="mb-0">
                <i className="bi bi-shield-lock me-2"></i>
                External Access Keys
              </h5>
              <Button variant="outline-primary" size="sm" onClick={loadKeys} disabled={loading}>
                {loading ? 'Refreshing...' : 'Refresh'}
              </Button>
            </Card.Header>
            <Card.Body>
              <div className="small text-muted mb-3">
                These keys can read only the approved product fields from the external access API.
              </div>
              <div className="table-responsive">
                <Table striped hover>
                  <thead>
                    <tr>
                      <th>API Key Name</th>
                      <th>Key Prefix</th>
                      <th>Status</th>
                      <th>Last Used</th>
                      <th>Notes</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {keys.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="text-center py-4 text-muted">
                          No external access keys created yet
                        </td>
                      </tr>
                    ) : (
                      keys.map((key) => (
                        <tr key={key.id}>
                          <td>
                            <div className="fw-semibold">{key.api_key_name}</div>
                            <div className="small text-muted">
                              Created {new Date(key.created_at).toLocaleString()}
                            </div>
                          </td>
                          <td className="font-monospace small">{key.key_prefix}</td>
                          <td>
                            <Badge bg={key.is_active ? 'success' : 'secondary'}>
                              {key.is_active ? 'Active' : 'Disabled'}
                            </Badge>
                          </td>
                          <td className="small">
                            {key.last_used_at ? new Date(key.last_used_at).toLocaleString() : 'Never'}
                          </td>
                          <td className="small text-muted">{key.notes || '-'}</td>
                          <td>
                            <div className="d-flex flex-wrap gap-1">
                              <Button
                                size="sm"
                                variant={key.is_active ? 'outline-warning' : 'outline-success'}
                                onClick={() => handleToggleActive(key)}
                              >
                                {key.is_active ? 'Disable' : 'Enable'}
                              </Button>
                              <Button
                                size="sm"
                                variant="outline-info"
                                onClick={() => handleRecreate(key)}
                              >
                                Recreate
                              </Button>
                              <Button
                                size="sm"
                                variant="outline-danger"
                                onClick={() => handleDelete(key)}
                              >
                                Delete
                              </Button>
                            </div>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </Table>
              </div>
            </Card.Body>
          </Card>
        </Col>
      </Row>
    </div>
  )
}

export default ExternalAccessSettings
