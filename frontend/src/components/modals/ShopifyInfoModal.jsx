import React, { useState, useEffect, useRef } from 'react'
import { Modal, Button, Spinner, Alert, Row, Col, Badge, Form } from 'react-bootstrap'
import apiClient from '../../services/api'
import { useApp } from '../../contexts/AppContext'

function ShopifyInfoModal({ show, onHide, productSku, language, languageName }) {
  const { showToast } = useApp()
  const [shopifyData, setShopifyData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [isNotFound, setIsNotFound] = useState(false)
  const [productData, setProductData] = useState(null)
  const createInitializedRef = useRef(false)
  const [creating, setCreating] = useState(false)
  const [createForm, setCreateForm] = useState({
    title: '',
    status: 'DRAFT',
    price: '',
    optionName: '',
    optionValue: '',
  })
  const [createMetafields, setCreateMetafields] = useState([])
  const [newMetafieldKey, setNewMetafieldKey] = useState('')
  const [newMetafieldValue, setNewMetafieldValue] = useState('')

  useEffect(() => {
    if (show && productSku) {
      createInitializedRef.current = false
      loadShopifyData()
      loadProductData()
    }
  }, [show, productSku, language])

  const loadProductData = async () => {
    try {
      const data = await apiClient.getProduct(productSku, { lang: language })
      setProductData(data)
      if (!createInitializedRef.current) {
        setCreateForm(prev => ({
          ...prev,
          price: data?.pa ? String(data.pa) : prev.price,
          optionName: prev.optionName || 'Size',
          optionValue:
            prev.optionValue ||
            (data?.weight ? `${Number(data.weight) * 1000}mg` : ''),
        }))
        const metafieldsFromProduct = Object.entries(data?.metafields || {}).map(
          ([key, value]) => ({ key, value })
        )
        setCreateMetafields(metafieldsFromProduct)
        createInitializedRef.current = true
      }
    } catch (err) {
      console.error('Failed to load product data for Shopify creation:', err)
    }
  }

  const loadShopifyData = async () => {
    setLoading(true)
    setError(null)
    setIsNotFound(false)
    try {
      const data = await apiClient.getShopifyProduct(productSku, language)
      setShopifyData(data)
    } catch (err) {
      console.error('Failed to load Shopify data:', err)
      setShopifyData(null)
      if (err?.status === 404) {
        setIsNotFound(true)
        setError('Shopify product not found.')
      } else {
        setError(err.message || 'Failed to load Shopify product information')
      }
    } finally {
      setLoading(false)
    }
  }

  const handleClose = () => {
    setShopifyData(null)
    setError(null)
    setIsNotFound(false)
    setProductData(null)
    createInitializedRef.current = false
    setCreateForm({
      title: '',
      status: 'DRAFT',
      price: '',
      optionName: '',
      optionValue: '',
    })
    setCreateMetafields([])
    setNewMetafieldKey('')
    setNewMetafieldValue('')
    onHide()
  }

  const handleCreateShopify = async () => {
    const title = createForm.title || productData?.title || ''
    if (!title) {
      showToast('Title is required to create Shopify product', 'warning')
      return
    }

    const optionName = createForm.optionName?.trim()
    const optionValue = createForm.optionValue?.trim()
    const price = createForm.price || (productData?.pa ? String(productData.pa) : '')
    const normalizedPrice = String(price ?? '').trim()
    const parsedPrice = Number.parseFloat(normalizedPrice)
    if (!normalizedPrice || Number.isNaN(parsedPrice) || parsedPrice <= 0) {
      showToast("Product price can't be 0", 'warning')
      return
    }
    if (!optionName || !optionValue) {
      showToast('Option name and value are required to create Shopify product', 'warning')
      return
    }

    const productOptions = [
      {
        name: optionName,
        values: [{ name: optionValue }],
      },
    ]

    const optionValues = [{ name: optionName, value: optionValue }]

    const metafields = createMetafields
      .filter(item => item.key && item.value)
      .map(item => ({
        namespace: 'custom',
        type: 'single_line_text_field',
        key: item.key,
        value: item.value,
      }))

    const productCreate = {
      title,
      status: createForm.status || 'DRAFT',
      productOptions,
      metafields,
    }

    try {
      setCreating(true)
      await apiClient.createShopifyProduct(productSku, {
        price: normalizedPrice,
        optionValues,
        productCreate,
        lang: language,
      })
      setError(null)
      setIsNotFound(false)
      showToast('Shopify product created successfully', 'success')
      await loadShopifyData()
    } catch (err) {
      console.error('Failed to create Shopify product:', err)
      showToast(err.message || 'Failed to create Shopify product', 'error')
    } finally {
      setCreating(false)
    }
  }

  const copyToClipboard = (text, label) => {
    navigator.clipboard.writeText(text)
    showToast(`${label} copied to clipboard`, 'success')
  }

  const variantFields = [
    { key: 'id', label: 'Variant ID', type: 'text' },
    { key: 'sku', label: 'SKU', type: 'text' },
    { key: 'title', label: 'Variant Title', type: 'text' },
    { key: 'barcode', label: 'Barcode', type: 'text' },
    { key: 'price', label: 'Price', type: 'currency' },
    { key: 'inventoryQuantity', label: 'Inventory Quantity', type: 'number' },
  ]

  const productFields = [
    { key: 'id', label: 'Product ID', type: 'text' },
    { key: 'title', label: 'Product Title', type: 'text' },
  ]

  const renderField = (field, data, prefix = '') => {
    const value = data?.[field.key]
    const fieldId = `${prefix}${field.key}`
    
    return (
      <Form.Group key={fieldId} className="mb-3">
        <Form.Label className="d-flex justify-content-between align-items-center">
          <span>{field.label}</span>
          {value && (
            <Button
              variant="link"
              size="sm"
              className="p-0 text-muted"
              onClick={() => copyToClipboard(String(value), field.label)}
              title="Copy to clipboard"
            >
              <i className="bi bi-clipboard"></i>
            </Button>
          )}
        </Form.Label>
        <Form.Control
          type="text"
          value={value ?? ''}
          readOnly
          className={!value ? 'text-muted fst-italic' : ''}
          placeholder={!value ? 'Not set' : ''}
        />
      </Form.Group>
    )
  }

  const renderMetafields = (metafields) => {
    if (!metafields?.nodes || metafields.nodes.length === 0) {
      return (
        <div className="text-muted text-center py-3">
          <i className="bi bi-tags me-2"></i>
          No metafields available
        </div>
      )
    }

    return (
      <div className="border rounded p-3">
        {metafields.nodes.map((metafield, index) => (
          <div
            key={index}
            className="d-flex justify-content-between align-items-center mb-2 p-2 border rounded"
          >
            <div className="flex-grow-1">
              <strong>{metafield.key}</strong>: <span className="text-muted">{metafield.value}</span>
            </div>
            <Button
              variant="link"
              size="sm"
              className="p-0 text-muted"
              onClick={() => copyToClipboard(metafield.value, metafield.key)}
              title="Copy value"
            >
              <i className="bi bi-clipboard"></i>
            </Button>
          </div>
        ))}
      </div>
    )
  }

  const handleAddCreateMetafield = () => {
    const key = newMetafieldKey.trim()
    const value = newMetafieldValue.trim()
    if (!key || !value) {
      showToast('Metafield key and value are required', 'warning')
      return
    }
    if (createMetafields.some(item => item.key === key)) {
      showToast('This metafield key already exists', 'warning')
      return
    }
    setCreateMetafields(prev => [...prev, { key, value }])
    setNewMetafieldKey('')
    setNewMetafieldValue('')
  }

  const handleRemoveCreateMetafield = (key) => {
    setCreateMetafields(prev => prev.filter(item => item.key !== key))
  }

  const renderCreateForm = () => (
    <div className="mt-3">
      <h6 className="border-bottom pb-2 mb-3">
        <i className="bi bi-plus-circle me-2"></i>
        Create Shopify Product
      </h6>
      <Row>
        <Col md={4}>
          <Form.Group className="mb-3">
            <Form.Label>SKU</Form.Label>
            <Form.Control
              type="text"
              value={productSku || ''}
              readOnly
              className="text-muted"
            />
          </Form.Group>
        </Col>
        <Col md={6}>
          <Form.Group className="mb-3">
            <Form.Label>Title</Form.Label>
            <Form.Control
              type="text"
              value={createForm.title}
              onChange={(e) => setCreateForm(prev => ({ ...prev, title: e.target.value }))}
              placeholder={productData?.title || ''}
            />
          </Form.Group>
        </Col>
        <Col md={2}>
          <Form.Group className="mb-3">
            <Form.Label>Status</Form.Label>
            <Form.Control type="text" value="Draft" readOnly className="text-muted" />
          </Form.Group>
        </Col>
      </Row>
      <Row>
        <Col md={6}>
          <Form.Group className="mb-3">
            <Form.Label>Price</Form.Label>
            <Form.Control
              type="text"
              value={createForm.price}
              onChange={(e) => setCreateForm(prev => ({ ...prev, price: e.target.value }))}
              placeholder="0.00"
            />
          </Form.Group>
        </Col>
      </Row>
      <Row>
        <Col md={6}>
          <Form.Group className="mb-3">
            <Form.Label>Option Name</Form.Label>
            <Form.Control
              type="text"
              value={createForm.optionName}
              onChange={(e) => setCreateForm(prev => ({ ...prev, optionName: e.target.value }))}
              placeholder=""
            />
          </Form.Group>
        </Col>
        <Col md={6}>
          <Form.Group className="mb-3">
            <Form.Label>Option Value</Form.Label>
            <Form.Control
              type="text"
              value={createForm.optionValue}
              onChange={(e) => setCreateForm(prev => ({ ...prev, optionValue: e.target.value }))}
              placeholder=""
            />
          </Form.Group>
        </Col>
      </Row>

      <div className="mb-3">
        <h6 className="mb-3">Metafields</h6>
        <Row className="align-items-end">
          <Col md={5}>
            <Form.Group className="mb-3">
              <Form.Label>Key</Form.Label>
              <Form.Control
                type="text"
                value={newMetafieldKey}
                onChange={(e) => setNewMetafieldKey(e.target.value)}
                placeholder="Key"
              />
            </Form.Group>
          </Col>
          <Col md={5}>
            <Form.Group className="mb-3">
              <Form.Label>Value</Form.Label>
              <Form.Control
                type="text"
                value={newMetafieldValue}
                onChange={(e) => setNewMetafieldValue(e.target.value)}
                placeholder="Value"
              />
            </Form.Group>
          </Col>
          <Col md={2}>
            <Button variant="outline-primary" className="w-100 mb-3" onClick={handleAddCreateMetafield}>
              <i className="bi bi-plus-lg"></i> Add
            </Button>
          </Col>
        </Row>

        {createMetafields.length === 0 ? (
          <div className="text-muted text-center py-3">
            <i className="bi bi-tags me-2"></i>
            No metafields configured
          </div>
        ) : (
          <div className="border rounded p-3">
            {createMetafields.map((metafield) => (
              <div
                key={metafield.key}
                className="d-flex justify-content-between align-items-center mb-2 p-2 border rounded"
              >
                <div className="flex-grow-1">
                  <strong>{metafield.key}</strong>: <span className="text-muted">{metafield.value}</span>
                </div>
                <Button
                  variant="outline-danger"
                  size="sm"
                  onClick={() => handleRemoveCreateMetafield(metafield.key)}
                >
                  <i className="bi bi-trash"></i> Remove
                </Button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )

  return (
    <Modal show={show} onHide={handleClose} size="lg">
      <Modal.Header closeButton>
        <Modal.Title>
          <i className="bi bi-shop me-2"></i>
          Shopify Information
          {languageName && (
            <Badge bg="info" className="ms-2">{languageName}</Badge>
          )}
        </Modal.Title>
      </Modal.Header>
      <Modal.Body style={{ maxHeight: '70vh', overflowY: 'auto' }}>
        {loading ? (
          <div className="text-center py-5">
            <Spinner animation="border" variant="primary" />
            <p className="mt-3 text-muted">Loading Shopify data...</p>
          </div>
        ) : error ? (
          <>
            <Alert variant={isNotFound ? 'warning' : 'danger'}>
              <i className="bi bi-exclamation-triangle me-2"></i>
              {error}
            </Alert>
            {isNotFound && renderCreateForm()}
          </>
        ) : shopifyData ? (
          <>
            <div className="mb-4">
              <h6 className="border-bottom pb-2 mb-3">
                <i className="bi bi-box-seam me-2"></i>
                Variant Information
              </h6>
              <Row>
                {variantFields.map((field) => (
                  <Col md={6} key={field.key}>
                    {renderField(field, shopifyData, 'variant-')}
                  </Col>
                ))}
              </Row>
            </div>

            <div className="mb-4">
              <h6 className="border-bottom pb-2 mb-3">
                <i className="bi bi-tags me-2"></i>
                Variant Metafields
              </h6>
              {renderMetafields(shopifyData.metafields)}
            </div>

            {shopifyData.product && (
              <>
                <div className="mb-4">
                  <h6 className="border-bottom pb-2 mb-3">
                    <i className="bi bi-bag me-2"></i>
                    Product Information
                  </h6>
                  <Row>
                    {productFields.map((field) => (
                      <Col md={6} key={field.key}>
                        {renderField(field, shopifyData.product, 'product-')}
                      </Col>
                    ))}
                  </Row>
                </div>

                <div className="mb-4">
                  <h6 className="border-bottom pb-2 mb-3">
                    <i className="bi bi-tags me-2"></i>
                    Product Metafields
                  </h6>
                  {renderMetafields(shopifyData.product.metafields)}
                </div>
              </>
            )}
          </>
        ) : (
          <div className="text-center py-5 text-muted">
            <i className="bi bi-shop" style={{ fontSize: '3rem' }}></i>
            <p className="mt-3">No Shopify data available</p>
          </div>
        )}
      </Modal.Body>
      <Modal.Footer>
        <Button variant="outline-secondary" onClick={loadShopifyData} disabled={loading}>
          <i className="bi bi-arrow-clockwise me-1"></i>
          Refresh
        </Button>
        {isNotFound && (
          <Button variant="primary" onClick={handleCreateShopify} disabled={loading || creating}>
            <i className="bi bi-plus-circle me-1"></i>
            {creating ? 'Creating...' : 'Create Shopify Product'}
          </Button>
        )}
        <Button variant="secondary" onClick={handleClose}>
          Close
        </Button>
      </Modal.Footer>
    </Modal>
  )
}

export default ShopifyInfoModal

