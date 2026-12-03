import React, { useState, useEffect } from 'react'
import { Modal, Button, Form, Row, Col } from 'react-bootstrap'
import { useSettings } from '../../contexts/SettingsContext'

const DEFAULT_COLUMNS = [
  'image', 'sku', 'title', 'brand', 'categorie', 'pa', 'stock',
  'weight', 'channels', 'is_dangerous', 'is_dropshipping', 'is_clearance', 'barcode', 'batchcode', 'metafields'
]

const COLUMN_CONFIG = {
  'image': { label: 'Image', sortable: false },
  'sku': { label: 'SKU', sortable: false },
  'title': { label: 'Title', sortable: true },
  'title_MKTP_variants': { label: 'Marketplace Titles', sortable: false },
  'brand': { label: 'Brand', sortable: false },
  'categorie': { label: 'Category', sortable: false },
  'pa': { label: 'Price', sortable: false },
  'stock': { label: 'Stock', sortable: true },
  'weight': { label: 'Weight', sortable: false },
  'length': { label: 'Length', sortable: false },
  'width': { label: 'Width', sortable: false },
  'height': { label: 'Height', sortable: false },
  'measurement': { label: 'Measurement', sortable: false },
  'channels': { label: 'Channels', sortable: false },
  'is_dangerous': { label: 'Safety', sortable: false },
  'is_dropshipping': { label: 'Dropshipping', sortable: false },
  'is_clearance': { label: 'Clearance', sortable: false },
  'picture_url': { label: 'Picture URL', sortable: false },
  'real_img_link': { label: 'Real Image Links', sortable: false },
  'barcode': { label: 'Barcodes', sortable: false },
  'batchcode': { label: 'Batch Code', sortable: false },
  'metafields': { label: 'Metafields', sortable: false },
  'desc_shopify': { label: 'Shopify Description', sortable: false },
}

function ColumnConfigModal({ show, onHide, visibleColumns, onColumnsChange }) {
  const { preferences, updateSetting } = useSettings()
  const [selectedColumns, setSelectedColumns] = useState([])

  useEffect(() => {
    if (show) {
      setSelectedColumns(visibleColumns || DEFAULT_COLUMNS)
    }
  }, [show, visibleColumns])

  const handleColumnToggle = (columnKey) => {
    setSelectedColumns(prev => {
      if (prev.includes(columnKey)) {
        return prev.filter(col => col !== columnKey)
      } else {
        return [...prev, columnKey]
      }
    })
  }

  const handleSelectAll = () => {
    setSelectedColumns(Object.keys(COLUMN_CONFIG))
  }

  const handleDeselectAll = () => {
    setSelectedColumns([])
  }

  const handleResetDefault = () => {
    setSelectedColumns([...DEFAULT_COLUMNS])
  }

  const handleApply = () => {
    if (selectedColumns.length === 0) {
      alert('Please select at least one column')
      return
    }
    onColumnsChange(selectedColumns)
    updateSetting('display', 'visibleColumns', selectedColumns)
    onHide()
  }

  return (
    <Modal show={show} onHide={onHide} size="lg">
      <Modal.Header closeButton>
        <Modal.Title>
          <i className="bi bi-columns-gap"></i> Configure Columns
        </Modal.Title>
      </Modal.Header>
      <Modal.Body>
        <div className="mb-3">
          <div className="d-flex justify-content-between align-items-center mb-3">
            <div>
              <strong>{selectedColumns.length} columns selected</strong>
            </div>
            <div className="d-flex gap-2">
              <Button variant="outline-primary" size="sm" onClick={handleSelectAll}>
                Select All
              </Button>
              <Button variant="outline-secondary" size="sm" onClick={handleDeselectAll}>
                Deselect All
              </Button>
              <Button variant="outline-info" size="sm" onClick={handleResetDefault}>
                Reset Default
              </Button>
            </div>
          </div>
        </div>

        <div style={{ maxHeight: '400px', overflowY: 'auto' }}>
          <Row>
            {Object.entries(COLUMN_CONFIG).map(([key, config]) => (
              <Col md={6} key={key} className="mb-2">
                <Form.Check
                  type="checkbox"
                  id={`column-${key}`}
                  label={
                    <span>
                      {config.label}
                      {config.sortable && (
                        <i className="bi bi-arrow-down-up ms-2 text-muted" style={{ fontSize: '0.8em' }}></i>
                      )}
                    </span>
                  }
                  checked={selectedColumns.includes(key)}
                  onChange={() => handleColumnToggle(key)}
                />
              </Col>
            ))}
          </Row>
        </div>
      </Modal.Body>
      <Modal.Footer>
        <Button variant="secondary" onClick={onHide}>
          Cancel
        </Button>
        <Button variant="primary" onClick={handleApply}>
          Apply Configuration
        </Button>
      </Modal.Footer>
    </Modal>
  )
}

export default ColumnConfigModal

