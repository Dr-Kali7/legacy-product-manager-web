import React, { useState, useEffect, useRef } from 'react'
import { Container, Row, Col, Button, Card, Pagination } from 'react-bootstrap'
import { useSearchParams } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { useApp } from '../contexts/AppContext'
import apiClient from '../services/api'
import useProducts from '../hooks/useProducts'
import ProductFilters from '../components/products/ProductFilters'
import ProductTable from '../components/products/ProductTable'
import ProductModal from '../components/products/ProductModal'
import ProductFamilyModal from '../components/products/ProductFamilyModal'
import ColumnConfigModal from '../components/modals/ColumnConfigModal'
import TranslationModal from '../components/modals/TranslationModal'
import ExportProductsModal from '../components/modals/ExportProductsModal'
function Products() {
  const { hasPermission } = useAuth()
  const { showToast } = useApp()
  const {
    products,
    currentPage,
    setCurrentPage,
    perPage,
    total,
    filters,
    sortField,
    sortDirection,
    loading,
    visibleColumns,
    setVisibleColumns,
    applyFilters,
    clearFilters,
    handleSort,
    clearSorting,
    deleteProduct,
    loadProducts,
  } = useProducts()

  const [searchParams, setSearchParams] = useSearchParams()

  const [showAddModal, setShowAddModal] = useState(false)
  const [editingProduct, setEditingProduct] = useState(null)
  const [showFamilyModal, setShowFamilyModal] = useState(false)
  const [editingFamilyId, setEditingFamilyId] = useState(null)
  const [editingFamilyPrimarySku, setEditingFamilyPrimarySku] = useState(null)
  const [combiningSku, setCombiningSku] = useState(null)
  // Ref, not state: a click handler reads this synchronously, so it stays correct even if two
  // clicks land before React re-renders with the updated state (state alone let rapid clicks
  // fire the materialize call multiple times in parallel).
  const combiningRef = useRef(null)

  useEffect(() => {
    const sku = searchParams.get('search')
    if (!sku) return
    setSearchParams({}, { replace: true })
    applyFilters({ search: sku })

    // Open modal immediately with cached data from the diff page (instant)
    const cached = sessionStorage.getItem('openProduct')
    sessionStorage.removeItem('openProduct')
    if (cached) {
      try {
        const partial = JSON.parse(cached)
        if (String(partial.sku) === String(sku)) {
          setEditingProduct(partial)
          setShowAddModal(true)
        }
      } catch { /* ignore */ }
    }

    // Fetch full product data in background and update the open modal
    apiClient.getProduct(sku).then((p) => {
      if (p) { setEditingProduct(p) }
    }).catch(() => {})
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const [showColumnConfig, setShowColumnConfig] = useState(false)
  const [showTranslationModal, setShowTranslationModal] = useState(false)
  const [showExportModal, setShowExportModal] = useState(false)
  const isSuperAdmin = hasPermission('super_admin')

  const totalPages = Math.ceil(total / perPage)

  const handleEdit = async (product) => {
    if (product.is_family) {
      // Mesh host rows are derived live and have no product_families record yet — materialize
      // one on demand (the only write; the list itself stays display-only), then open it.
      if (!product.family_id && product.is_mesh_family) {
        if (combiningRef.current) return
        combiningRef.current = product.sku
        setCombiningSku(product.sku)
        try {
          const memberSkus = product.family_member_skus || []
          const primarySku = product.primary_sku || memberSkus[0]
          const family = await apiClient.combineProductsIntoFamily(primarySku, memberSkus)
          apiClient.clearCache()
          setEditingFamilyId(family.family_id)
          setEditingFamilyPrimarySku(primarySku)
          setShowFamilyModal(true)
          loadProducts()
        } catch (error) {
          console.error('Failed to open combined product:', error)
          showToast(error.message || 'Failed to open combined product', 'error')
        } finally {
          combiningRef.current = null
          setCombiningSku(null)
        }
        return
      }
      setEditingFamilyId(product.family_id)
      setEditingFamilyPrimarySku(product.primary_sku || product.sku)
      setShowFamilyModal(true)
      return
    }
    setEditingProduct(product)
    setShowAddModal(true)
  }

  const handleDelete = async (product) => {
    if (window.confirm(`Are you sure you want to delete product ${product.sku}?`)) {
      try {
        await deleteProduct(product.sku || product.id)
      } catch (error) {
        // Error already handled in hook
      }
    }
  }

  const handleFiltersChange = (newFilters) => {
    applyFilters(newFilters)
  }

  const handlePageChange = (page) => {
    setCurrentPage(page)
  }

  const renderPagination = () => {
    const items = []
    const maxVisible = 5
    let startPage = Math.max(1, currentPage - Math.floor(maxVisible / 2))
    let endPage = Math.min(totalPages, startPage + maxVisible - 1)

    if (endPage - startPage < maxVisible - 1) {
      startPage = Math.max(1, endPage - maxVisible + 1)
    }

    if (startPage > 1) {
      items.push(
        <Pagination.Item key={1} onClick={() => handlePageChange(1)}>
          1
        </Pagination.Item>
      )
      if (startPage > 2) {
        items.push(<Pagination.Ellipsis key="ellipsis-start" />)
      }
    }

    for (let i = startPage; i <= endPage; i++) {
      items.push(
        <Pagination.Item
          key={i}
          active={i === currentPage}
          onClick={() => handlePageChange(i)}
        >
          {i}
        </Pagination.Item>
      )
    }

    if (endPage < totalPages) {
      if (endPage < totalPages - 1) {
        items.push(<Pagination.Ellipsis key="ellipsis-end" />)
      }
      items.push(
        <Pagination.Item key={totalPages} onClick={() => handlePageChange(totalPages)}>
          {totalPages}
        </Pagination.Item>
      )
    }

    return items
  }

  return (
    <Container fluid className="mt-3">
      <Row>
        <Col xs={12}>
          <div className="d-flex justify-content-between align-items-center mb-3">
            <h2>
              <i className="bi bi-box me-2"></i>
              Products
            </h2>
            <div className="d-flex gap-2">
              <Button variant="outline-secondary" onClick={() => setShowColumnConfig(true)}>
                <i className="bi bi-columns-gap me-1"></i>
                Configure Columns
              </Button>
              {sortField && (
                <Button variant="outline-warning" onClick={clearSorting}>
                  <i className="bi bi-arrow-clockwise me-1"></i>
                  Clear Sorting
                </Button>
              )}
              {isSuperAdmin && (
                <Button variant="outline-info" onClick={() => setShowTranslationModal(true)}>
                  <i className="bi bi-translate me-1"></i>
                  Translate Products
                </Button>
              )}
              <Button variant="outline-success" onClick={() => setShowExportModal(true)}>
                <i className="bi bi-download me-1"></i>
                Export Products
              </Button>
              <Button variant="primary" onClick={() => setShowAddModal(true)}>
                <i className="bi bi-plus me-1"></i>
                Add Product
              </Button>
            </div>
          </div>
        </Col>
      </Row>

      <ProductFilters
        filters={filters}
        onFiltersChange={handleFiltersChange}
        onClearFilters={clearFilters}
      />

      <Row>
        <Col xs={12}>
          <Card>
            <Card.Body>
              {loading ? (
                <div className="text-center py-5">
                  <div className="spinner-border text-primary" role="status">
                    <span className="visually-hidden">Loading...</span>
                  </div>
                  <p className="mt-3 text-muted">Loading products...</p>
                </div>
              ) : (
                <>
                  <ProductTable
                    products={products}
                    sortField={sortField}
                    sortDirection={sortDirection}
                    visibleColumns={visibleColumns}
                    onSort={handleSort}
                    onEdit={handleEdit}
                    onDelete={handleDelete}
                    combiningSku={combiningSku}
                  />

                  {totalPages > 1 && (
                    <>
                      <div className="mb-3 mt-3">
                        <p className="text-muted mb-0">
                          Showing {(currentPage - 1) * perPage + 1} to{' '}
                          {Math.min(currentPage * perPage, total)} of {total} products
                        </p>
                      </div>
                      <Pagination className="justify-content-center">
                        <Pagination.Prev
                          disabled={currentPage === 1}
                          onClick={() => handlePageChange(currentPage - 1)}
                        />
                        {renderPagination()}
                        <Pagination.Next
                          disabled={currentPage === totalPages}
                          onClick={() => handlePageChange(currentPage + 1)}
                        />
                      </Pagination>
                    </>
                  )}
                </>
              )}
            </Card.Body>
          </Card>
        </Col>
      </Row>

      <ProductModal
        show={showAddModal}
        onHide={() => {
          setShowAddModal(false)
          setEditingProduct(null)
        }}
        product={editingProduct}
        onSave={() => {
          loadProducts()
        }}
        onNavigateToProduct={(sku) => {
          setEditingProduct({ sku })
          setShowAddModal(true)
        }}
        onBackToFamily={(familyId) => {
          setShowAddModal(false)
          setEditingProduct(null)
          setEditingFamilyId(familyId)
          setShowFamilyModal(true)
        }}
      />

      <ProductFamilyModal
        show={showFamilyModal}
        onHide={() => {
          setShowFamilyModal(false)
          setEditingFamilyId(null)
          setEditingFamilyPrimarySku(null)
        }}
        familyId={editingFamilyId}
        currentSku={editingFamilyPrimarySku}
        onSave={() => loadProducts()}
        onOpenProduct={(sku) => {
          setShowFamilyModal(false)
          setEditingFamilyId(null)
          setEditingFamilyPrimarySku(null)
          setEditingProduct({ sku })
          setShowAddModal(true)
        }}
      />

      <ColumnConfigModal
        show={showColumnConfig}
        onHide={() => setShowColumnConfig(false)}
        visibleColumns={visibleColumns}
        onColumnsChange={setVisibleColumns}
      />

      <TranslationModal
        show={showTranslationModal}
        onHide={() => setShowTranslationModal(false)}
      />

      <ExportProductsModal
        show={showExportModal}
        onHide={() => setShowExportModal(false)}
      />
    </Container>
  )
}

export default Products
