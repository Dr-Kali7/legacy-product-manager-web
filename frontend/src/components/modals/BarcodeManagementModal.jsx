import React, { useState, useEffect } from 'react'
import { Modal, Button, Form, Alert, Badge } from 'react-bootstrap'
import apiClient from '../../services/api'
import { useApp } from '../../contexts/AppContext'
import { useSettings } from '../../contexts/SettingsContext'
import { copyToClipboard } from '../../utils/helpers'

function BarcodeManagementModal({ show, onHide, productSku, barcodes, onBarcodesChange }) {
  const { showToast, showLoading, hideLoading } = useApp()
  const { settings, preferences } = useSettings()
  const [currentBarcodes, setCurrentBarcodes] = useState([])
  const [newBarcode, setNewBarcode] = useState('')
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (show && productSku) {
      loadBarcodes()
    } else {
      setCurrentBarcodes(barcodes || [])
    }
  }, [show, productSku])

  const loadBarcodes = async () => {
    try {
      const currentLanguage = settings?.general?.language || preferences?.language || 'en'
      const product = await apiClient.getProduct(productSku, { lang: currentLanguage })
      setCurrentBarcodes(product.barcode || [])
    } catch (error) {
      console.error('Failed to load barcodes:', error)
      setCurrentBarcodes(barcodes || [])
    }
  }

  const handleAddBarcode = async () => {
    const barcode = newBarcode.trim()
    if (!barcode) {
      setError('Please enter a barcode')
      return
    }

    if (currentBarcodes.includes(barcode)) {
      setError('This barcode already exists in this product')
      return
    }

    try {
      const response = await apiClient.checkBarcodeDuplicate(barcode)
      if (response?.exists && response.product_sku !== productSku) {
        setError(`This barcode exists on product ${response.product_sku}`)
        return
      }

      setCurrentBarcodes([...currentBarcodes, barcode])
      setNewBarcode('')
      setError('')
      setSuccess(`Barcode ${barcode} added successfully`)
      setTimeout(() => setSuccess(''), 3000)
    } catch (error) {
      console.error('Failed to check barcode:', error)
      // Still allow adding but show warning
      setCurrentBarcodes([...currentBarcodes, barcode])
      setNewBarcode('')
      setError('')
      setSuccess(`Barcode ${barcode} added (duplicate check failed)`)
      setTimeout(() => setSuccess(''), 3000)
    }
  }

  const handleDeleteBarcode = (index) => {
    const barcode = currentBarcodes[index]
    if (window.confirm(`Are you sure you want to delete barcode "${barcode}"?`)) {
      setCurrentBarcodes(currentBarcodes.filter((_, i) => i !== index))
      setSuccess(`Barcode ${barcode} deleted`)
      setTimeout(() => setSuccess(''), 3000)
    }
  }

  const handleCopyBarcode = async (barcode) => {
    try {
      const ok = await copyToClipboard(barcode)
      if (ok) {
        setSuccess(`Barcode ${barcode} copied to clipboard`)
        setTimeout(() => setSuccess(''), 3000)
      } else {
        setError('Copy blocked by browser')
        setTimeout(() => setError(''), 5000)
      }
    } catch (error) {
      setError('Copy failed')
      setTimeout(() => setError(''), 5000)
    }
  }

  const handleSave = async () => {
    try {
      setLoading(true)
      showLoading('Saving barcodes...')
      await apiClient.updateProductBarcodes(productSku, currentBarcodes)
      onBarcodesChange(currentBarcodes)
      // Clear cache to ensure fresh data on next load
      apiClient.clearCache()
      showToast('Barcodes saved successfully', 'success')
      onHide()
    } catch (error) {
      console.error('Failed to save barcodes:', error)
      showToast(error.message || 'Failed to save barcodes', 'error')
    } finally {
      setLoading(false)
      hideLoading()
    }
  }

  return (
    <Modal show={show} onHide={onHide} size="lg">
      <Modal.Header closeButton>
        <Modal.Title>Manage Barcodes</Modal.Title>
      </Modal.Header>
      <Modal.Body>
        <div className="mb-4">
          <h6 className="mb-3">Add New Barcode</h6>
          <div className="input-group">
            <Form.Control
              type="text"
              value={newBarcode}
              onChange={(e) => setNewBarcode(e.target.value)}
              onKeyPress={(e) => {
                if (e.key === 'Enter') {
                  handleAddBarcode()
                }
              }}
              placeholder="Enter barcode"
            />
            <Button variant="primary" onClick={handleAddBarcode}>
              <i className="bi bi-plus"></i> Add
            </Button>
          </div>
        </div>

        {error && (
          <Alert variant="danger" dismissible onClose={() => setError('')}>
            <i className="bi bi-exclamation-triangle"></i> {error}
          </Alert>
        )}

        {success && (
          <Alert variant="success" dismissible onClose={() => setSuccess('')}>
            <i className="bi bi-check-circle"></i> {success}
          </Alert>
        )}

        <div className="mb-3">
          <h6 className="mb-3">Existing Barcodes</h6>
          {currentBarcodes.length === 0 ? (
            <div className="text-muted text-center py-3">
              <i className="bi bi-upc-scan"></i>
              <p className="mb-0">No barcodes configured for this product</p>
            </div>
          ) : (
            <div className="border rounded p-3">
              {currentBarcodes.map((barcode, index) => (
                <div key={index} className="d-flex justify-content-between align-items-center py-2 border-bottom">
                  <div className="fw-medium">{barcode}</div>
                  <div>
                    <Button
                      variant="outline-secondary"
                      size="sm"
                      className="me-2"
                      onClick={() => handleCopyBarcode(barcode)}
                    >
                      <i className="bi bi-clipboard"></i>
                    </Button>
                    <Button
                      variant="outline-danger"
                      size="sm"
                      onClick={() => handleDeleteBarcode(index)}
                    >
                      <i className="bi bi-trash"></i>
                    </Button>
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

export default BarcodeManagementModal

