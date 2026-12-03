import React, { useState, useEffect } from 'react'
import { Container, Row, Col, Button, Card, Form, Modal, Table, Pagination, Badge } from 'react-bootstrap'
import usePacks from '../hooks/usePacks'
import { useApp } from '../contexts/AppContext'
import { useAuth } from '../contexts/AuthContext'
import apiClient from '../services/api'

function Packs() {
  const {
    packs,
    loading,
    searchTerm,
    setSearchTerm,
    createPack,
    updatePack,
    deletePack,
  } = usePacks()

  const { showToast, showLoading, hideLoading } = useApp()
  const { hasPermission } = useAuth()
  
  // Role-based permissions based on packs.py
  // super_admin: view, add, edit, delete
  // editor: view, add (no edit, delete)
  // contributor: view, edit (no add, delete)
  // viewer: view only
  const canAdd = hasPermission('super_admin') || hasPermission('editor')
  const canEdit = hasPermission('super_admin') || hasPermission('contributor')
  const canDelete = hasPermission('super_admin')

  const [showModal, setShowModal] = useState(false)
  const [editingPack, setEditingPack] = useState(null)
  const [formData, setFormData] = useState({
    pack_name: '',
  })
  const [products, setProducts] = useState([])
  const [availableProducts, setAvailableProducts] = useState([])
  const [productSearchTerm, setProductSearchTerm] = useState('')

  const [currentPage, setCurrentPage] = useState(1)
  const itemsPerPage = 10

  useEffect(() => {
    const loadProducts = async () => {
      try {
        const response = await apiClient.getProducts({ limit: 5000 })
        if (response?.products) {
          setAvailableProducts(response.products)
        }
      } catch (error) {
        console.error('Failed to load products:', error)
      }
    }
    loadProducts()
  }, [])

  useEffect(() => {
    if (showModal && editingPack) {
      setFormData({
        pack_name: editingPack.pack_name || '',
      })
      setProducts(editingPack.products || [])
    } else if (showModal && !editingPack) {
      setFormData({ pack_name: '' })
      setProducts([])
    }
    setProductSearchTerm('')
  }, [showModal, editingPack])

  const handleAdd = () => {
    setEditingPack(null)
    setShowModal(true)
  }

  const handleEdit = (pack) => {
    setEditingPack(pack)
    setShowModal(true)
  }

  const handleDelete = async (pack) => {
    if (window.confirm(`Are you sure you want to delete pack "${pack.pack_name}"?`)) {
      try {
        await deletePack(pack.id)
      } catch (error) {
        // Error already handled in hook
      }
    }
  }

  const handleAddProduct = (skuToAdd = null) => {
    const sku = (skuToAdd || productSearchTerm).trim()
    if (!sku) {
      showToast('Please enter a product SKU', 'error')
      return
    }

    if (products.some(p => p.sku === sku)) {
      showToast('Product already added to pack', 'error')
      return
    }

    const productExists = availableProducts.some(p => p.sku === sku)
    if (!productExists) {
      showToast('Product not found. Please enter a valid SKU', 'error')
      return
    }

    setProducts([...products, { sku, quantity: 1 }])
    setProductSearchTerm('')
  }

  const handleRemoveProduct = (index) => {
    setProducts(products.filter((_, i) => i !== index))
  }

  const handleProductQuantityChange = (index, quantity) => {
    const newProducts = [...products]
    newProducts[index].quantity = Math.max(1, parseInt(quantity) || 1)
    setProducts(newProducts)
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    
    if (!formData.pack_name.trim()) {
      showToast('Please enter a pack name', 'error')
      return
    }

    if (products.length === 0) {
      showToast('Please add at least one product to the pack', 'error')
      return
    }

    try {
      const packData = {
        pack_name: formData.pack_name.trim(),
        products: products,
      }

      if (editingPack) {
        await updatePack(editingPack.id, packData)
      } else {
        await createPack(packData)
      }
      
      setShowModal(false)
    } catch (error) {
      console.error('Failed to save pack:', error)
    }
  }

  const filteredAvailableProducts = availableProducts.filter(product => {
    if (!productSearchTerm) return false
    const search = productSearchTerm.toLowerCase()
    return (
      product.sku?.toLowerCase().includes(search) ||
      product.title?.toLowerCase().includes(search)
    )
  }).slice(0, 5)

  useEffect(() => {
    setCurrentPage(1)
  }, [searchTerm])

  const totalPages = Math.ceil(packs.length / itemsPerPage)
  const startIndex = (currentPage - 1) * itemsPerPage
  const paginatedPacks = packs.slice(startIndex, startIndex + itemsPerPage)

  const getPageNumbers = () => {
    const pages = []
    const maxVisiblePages = 5
    let startPage = Math.max(1, currentPage - Math.floor(maxVisiblePages / 2))
    let endPage = Math.min(totalPages, startPage + maxVisiblePages - 1)
    
    if (endPage - startPage + 1 < maxVisiblePages) {
      startPage = Math.max(1, endPage - maxVisiblePages + 1)
    }
    
    for (let i = startPage; i <= endPage; i++) {
      pages.push(i)
    }
    return pages
  }

  return (
    <Container fluid className="mt-3">
      <Row>
        <Col xs={12}>
          <div className="d-flex justify-content-between align-items-center mb-3">
            <h2>
              <i className="bi bi-box-seam me-2"></i>
              Packs
            </h2>
            {canAdd && (
              <Button variant="primary" onClick={handleAdd}>
                <i className="bi bi-plus me-1"></i>
                Add Pack
              </Button>
            )}
          </div>
        </Col>
      </Row>

      <Row className="mb-3">
        <Col md={4}>
          <Form.Control
            type="text"
            placeholder="Search packs..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </Col>
      </Row>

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
                <div className="table-responsive">
                  <Table striped hover id="packs-table">
                    <thead>
                      <tr>
                        <th>#</th>
                        <th>Pack Name</th>
                        <th>Products</th>
                        <th>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {packs.length === 0 ? (
                        <tr>
                          <td colSpan="4" className="text-center py-4">
                            <p className="text-muted mb-0">No packs found</p>
                          </td>
                        </tr>
                      ) : (
                        paginatedPacks.map((pack, index) => (
                          <tr 
                            key={pack.id}
                            onClick={() => canEdit && handleEdit(pack)}
                            style={{ cursor: canEdit ? 'pointer' : 'default' }}
                          >
                            <td className="align-middle">{startIndex + index + 1}</td>
                            <td className="align-middle">{pack.pack_name}</td>
                            <td className="align-middle">
                              {pack.products && pack.products.length > 0 ? (
                                <div className="d-flex flex-wrap gap-1">
                                  {pack.products.slice(0, 3).map((product, idx) => (
                                    <Badge key={idx} bg="secondary">
                                      {product.sku} (x{product.quantity})
                                    </Badge>
                                  ))}
                                  {pack.products.length > 3 && (
                                    <Badge bg="secondary">
                                      +{pack.products.length - 3}
                                    </Badge>
                                  )}
                                </div>
                              ) : (
                                <span className="text-muted">No products</span>
                              )}
                            </td>
                            <td className="align-middle">
                              {(canEdit || canDelete) && (
                                <div className="d-flex gap-1">
                                  {canEdit && (
                                    <Button
                                      variant="outline-primary"
                                      size="sm"
                                      onClick={(e) => {
                                        e.stopPropagation()
                                        handleEdit(pack)
                                      }}
                                    >
                                      <i className="bi bi-pencil"></i>
                                    </Button>
                                  )}
                                  {canDelete && (
                                    <Button
                                      variant="outline-danger"
                                      size="sm"
                                      onClick={(e) => {
                                        e.stopPropagation()
                                        handleDelete(pack)
                                      }}
                                    >
                                      <i className="bi bi-trash"></i>
                                    </Button>
                                  )}
                                </div>
                              )}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </Table>
                </div>
              )}
              
              {/* Pagination */}
              {!loading && packs.length > itemsPerPage && (
                <div className="d-flex justify-content-between align-items-center mt-3 pt-3 border-top">
                  <small className="text-muted">
                    Showing {startIndex + 1}-{Math.min(startIndex + itemsPerPage, packs.length)} of {packs.length} packs
                  </small>
                  <Pagination className="mb-0">
                    <Pagination.First 
                      onClick={() => setCurrentPage(1)} 
                      disabled={currentPage === 1}
                    />
                    <Pagination.Prev 
                      onClick={() => setCurrentPage(prev => Math.max(1, prev - 1))} 
                      disabled={currentPage === 1}
                    />
                    {getPageNumbers().map(page => (
                      <Pagination.Item
                        key={page}
                        active={page === currentPage}
                        onClick={() => setCurrentPage(page)}
                      >
                        {page}
                      </Pagination.Item>
                    ))}
                    <Pagination.Next 
                      onClick={() => setCurrentPage(prev => Math.min(totalPages, prev + 1))} 
                      disabled={currentPage === totalPages}
                    />
                    <Pagination.Last 
                      onClick={() => setCurrentPage(totalPages)} 
                      disabled={currentPage === totalPages}
                    />
                  </Pagination>
                </div>
              )}
            </Card.Body>
          </Card>
        </Col>
      </Row>

      <Modal show={showModal} onHide={() => setShowModal(false)} size="lg">
        <Modal.Header closeButton>
          <Modal.Title>{editingPack ? 'Edit Pack' : 'Add Pack'}</Modal.Title>
        </Modal.Header>
        <Form onSubmit={handleSubmit}>
          <Modal.Body style={{ maxHeight: '70vh', overflowY: 'auto' }}>
            {/* Pack Name Section */}
            <Form.Group className="mb-4">
              <Form.Label>Pack Name</Form.Label>
              <Form.Control
                type="text"
                value={formData.pack_name}
                onChange={(e) => setFormData({ ...formData, pack_name: e.target.value })}
                required
                placeholder="Enter pack name"
                className="form-control-lg"
              />
            </Form.Group>

            {/* Products Section */}
            <div className="mb-4">
              <div className="d-flex justify-content-between align-items-center mb-3">
                <h5 className="mb-0">Products</h5>
              </div>

              {/* Add Product Input */}
              <div className="mb-3">
                <Row>
                  <Col md={8}>
                    <Form.Control
                      type="text"
                      placeholder="Enter product SKU..."
                      value={productSearchTerm}
                      onChange={(e) => setProductSearchTerm(e.target.value)}
                      onKeyPress={(e) => {
                        if (e.key === 'Enter') {
                          e.preventDefault()
                          handleAddProduct()
                        }
                      }}
                    />
                    {productSearchTerm && filteredAvailableProducts.length > 0 && (
                      <div className="position-relative">
                        <div className="list-group position-absolute w-100" style={{ zIndex: 1000, maxHeight: '200px', overflowY: 'auto' }}>
                          {filteredAvailableProducts.map((product) => (
                            <button
                              key={product.sku}
                              type="button"
                              className="list-group-item list-group-item-action"
                              onClick={() => handleAddProduct(product.sku)}
                            >
                              <strong>{product.sku}</strong> - {product.title || 'N/A'}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                  </Col>
                  <Col md={4}>
                    <Button variant="outline-primary" onClick={handleAddProduct} className="w-100">
                      <i className="bi bi-plus"></i> Add Product
                    </Button>
                  </Col>
                </Row>
              </div>

              {/* Products List */}
              {products.length === 0 ? (
                <div className="text-center text-muted py-4 border rounded">
                  <i className="bi bi-box-seam" style={{ fontSize: '3rem' }}></i>
                  <p className="mb-0 mt-2">No products added yet</p>
                </div>
              ) : (
                <div className="table-responsive">
                  <Table striped hover>
                    <thead>
                      <tr>
                        <th>SKU</th>
                        <th>Quantity</th>
                        <th>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {products.map((product, index) => (
                        <tr key={index}>
                          <td className="align-middle">
                            <Badge bg="primary">{product.sku}</Badge>
                          </td>
                          <td className="align-middle">
                            <Form.Control
                              type="number"
                              min="1"
                              value={product.quantity}
                              onChange={(e) => handleProductQuantityChange(index, e.target.value)}
                              style={{ width: '100px' }}
                            />
                          </td>
                          <td className="align-middle">
                            <Button
                              variant="outline-danger"
                              size="sm"
                              onClick={() => handleRemoveProduct(index)}
                            >
                              <i className="bi bi-trash"></i>
                            </Button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                </div>
              )}
            </div>
          </Modal.Body>
          <Modal.Footer>
            <Button variant="secondary" onClick={() => setShowModal(false)}>
              Cancel
            </Button>
            <Button variant="primary" type="submit">
              {editingPack ? 'Update' : 'Create'} Pack
            </Button>
          </Modal.Footer>
        </Form>
      </Modal>
    </Container>
  )
}

export default Packs

