import React, { useState, useEffect } from 'react'
import { Modal, Button, Form, Alert, Row, Col } from 'react-bootstrap'
import apiClient from '../../services/api'
import { useApp } from '../../contexts/AppContext'

function CategoryMetafieldsModal({ show, onHide, category, onMetafieldsChange }) {
  const { showToast, showLoading, hideLoading } = useApp()
  const [currentMetafields, setCurrentMetafields] = useState({})
  const [newKey, setNewKey] = useState('')
  const [newValue, setNewValue] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (show && category) {
      setCurrentMetafields(category.metafields || {})
      setNewKey('')
      setNewValue('')
      setError('')
    }
  }, [show, category])

  const handleAddMetafield = () => {
    const key = newKey.trim()
    const value = newValue.trim()

    if (!key) {
      setError('Please enter a key')
      return
    }

    if (currentMetafields.hasOwnProperty(key)) {
      setError('This key already exists. Please use a different key.')
      return
    }

    // Value is optional, so we allow empty values
    setCurrentMetafields({ ...currentMetafields, [key]: value })
    setNewKey('')
    setNewValue('')
    setError('')
  }

  const handleSave = async () => {
    if (!category || !category.id) {
      setError('Category information is missing')
      return
    }

    try {
      setLoading(true)
      showLoading('Saving metafields...')
      
      await apiClient.updateCategory(category.id, {
        id: category.id,
        metafields: currentMetafields
      })
      
      onMetafieldsChange(currentMetafields)
      // Clear cache to ensure fresh data on next load
      apiClient.clearCache()
      showToast('Metafields saved successfully', 'success')
      onHide()
    } catch (error) {
      console.error('Failed to save metafields:', error)
      showToast(error.message || 'Failed to save metafields', 'error')
    } finally {
      setLoading(false)
      hideLoading()
    }
  }

  return (
    <Modal show={show} onHide={onHide} size="lg">
      <Modal.Header closeButton>
        <Modal.Title>Manage Metafields - {category?.name}</Modal.Title>
      </Modal.Header>
      <Modal.Body>
        <div className="mb-4">
          <h6 className="mb-3">Add New Metafield</h6>
          <Row>
            <Col md={5}>
              <Form.Label>Key</Form.Label>
              <Form.Control
                type="text"
                value={newKey}
                onChange={(e) => setNewKey(e.target.value)}
                onKeyPress={(e) => {
                  if (e.key === 'Enter') {
                    document.getElementById('new-metafield-value')?.focus()
                  }
                }}
                placeholder="Enter metafield key"
              />
            </Col>
            <Col md={5}>
              <Form.Label>Default Value (Optional)</Form.Label>
              <Form.Control
                id="new-metafield-value"
                type="text"
                value={newValue}
                onChange={(e) => setNewValue(e.target.value)}
                onKeyPress={(e) => {
                  if (e.key === 'Enter') {
                    handleAddMetafield()
                  }
                }}
                placeholder="Enter default value (optional)"
              />
            </Col>
            <Col md={2} className="d-flex align-items-end">
              <Button variant="primary" className="w-100" onClick={handleAddMetafield}>
                <i className="bi bi-plus"></i> Add
              </Button>
            </Col>
          </Row>
        </div>

        {error && (
          <Alert variant="danger" dismissible onClose={() => setError('')}>
            <i className="bi bi-exclamation-triangle"></i> {error}
          </Alert>
        )}

        <div className="mb-3">
          <div className="d-flex justify-content-between align-items-center mb-2">
            <h6 className="mb-0">Existing Metafields</h6>
            <small className="text-muted">
              <i className="bi bi-info-circle me-1"></i>
              Metafields cannot be deleted
            </small>
          </div>
          {Object.keys(currentMetafields).length === 0 ? (
            <div className="text-muted text-center py-3">
              <i className="bi bi-tags"></i>
              <p className="mb-0">No metafields configured for this category</p>
            </div>
          ) : (
            <div className="border rounded p-3">
              {Object.entries(currentMetafields).map(([key, value]) => (
                <div key={key} className="d-flex justify-content-between align-items-center mb-2 p-2 border rounded bg-light">
                  <div className="flex-grow-1">
                    <strong>{key}</strong>: <span className="text-muted">{value || '(empty)'}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </Modal.Body>
      <Modal.Footer>
        <Button variant="secondary" onClick={onHide} disabled={loading}>
          Close
        </Button>
        <Button variant="primary" onClick={handleSave} disabled={loading}>
          {loading ? 'Saving...' : 'Save Changes'}
        </Button>
      </Modal.Footer>
    </Modal>
  )
}

export default CategoryMetafieldsModal

