import React, { useEffect, useRef, useState } from 'react'
import { Modal, Button, Form, Row, Col, Badge, Spinner } from 'react-bootstrap'
import apiClient from '../../services/api'
import { useApp } from '../../contexts/AppContext'
import CategoryManagementModal from '../modals/CategoryManagementModal'

const withCacheBuster = (url) => apiClient.addCacheBuster(url)

// Module-level (not component state) so it survives the modal closing — reopening the same
// family shows this instantly instead of refetching the family doc + every member from scratch.
const familyCache = new Map()

const AUTOSAVE_DEBOUNCE_MS = 15000
const SEARCH_DEBOUNCE_MS = 300

const fileToBase64 = (file) => new Promise((resolve, reject) => {
  const reader = new FileReader()
  reader.onload = () => resolve(reader.result)
  reader.onerror = reject
  reader.readAsDataURL(file)
})

const firstImageUrl = (product) => {
  const imgs = product?.ecommerce_images
  if (!Array.isArray(imgs) || imgs.length === 0) {
    return null
  }
  const first = imgs[0]
  return typeof first === 'string' ? first : first?.url
}

const toFloatOrNull = (v) => {
  if (v === null || v === undefined || v === '') {
    return null
  }
  const n = parseFloat(v)
  return Number.isNaN(n) ? null : n
}

// Same closeness ranking as ProductVariantsSection's add-existing-product search.
const matchScore = (product, query) => {
  const q = query.toLowerCase()
  const sku = String(product.sku || '').toLowerCase()
  const title = String(product.title || '').toLowerCase()
  const barcodes = (Array.isArray(product.barcode) ? product.barcode : [product.barcode])
    .map((b) => String(b || '').toLowerCase())
  if (sku === q || barcodes.includes(q)) return 0
  if (sku.startsWith(q)) return 1
  if (barcodes.some((b) => b.startsWith(q))) return 2
  if (title.startsWith(q)) return 3
  if (sku.includes(q)) return 4
  if (barcodes.some((b) => b.includes(q))) return 5
  if (title.includes(q)) return 6
  return 7
}

// Maps a member row's editable field to that member's own product document field. Only the
// field actually edited gets sent, matching the single-key-write rule already established in
// ProductVariantsSection.jsx — sending a whole locally-held object risks clobbering another
// field that's gone stale relative to Firestore.
const MEMBER_FIELD_TO_PRODUCT_FIELD = {
  measurement: 'measurement',
  barcode: 'barcode',
  stock: 'stock',
  price: 'pa',
}

function ProductFamilyModal({ show, onHide, familyId, currentSku, onSave, onOpenProduct }) {
  const { showToast } = useApp()
  const [loading, setLoading] = useState(false)
  const [family, setFamily] = useState(null)
  const [members, setMembers] = useState([])
  const [expandedIndices, setExpandedIndices] = useState(() => new Set())
  const [autoSaveStatus, setAutoSaveStatus] = useState('idle')
  const [uploadingSku, setUploadingSku] = useState(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [searchResults, setSearchResults] = useState([])
  const [searching, setSearching] = useState(false)
  const [showSearchResults, setShowSearchResults] = useState(false)
  const [addingMember, setAddingMember] = useState(false)
  const [showCategoryModal, setShowCategoryModal] = useState(false)

  const fileInputRefs = useRef({})
  // Keyed per field (not shared) so editing two different fields inside the debounce window
  // can't cancel each other's pending save — each field gets its own independent timer.
  const familyFieldTimerRefs = useRef({})
  const pendingFamilyFieldRefs = useRef({})
  const memberFieldTimerRefs = useRef({})
  const pendingMemberFieldRefs = useRef({})
  const searchDebounceRef = useRef(null)
  const addingMemberRef = useRef(false)

  const loadFamily = async ({ background = false } = {}) => {
    if (!familyId) return
    if (!background) setLoading(true)
    try {
      const familyData = await apiClient.getProductFamily(familyId)
      const memberSkus = familyData?.member_skus || []
      const fetched = await Promise.all(
        memberSkus.map((sku) => apiClient.getProduct(sku).catch(() => null))
      )
      const freshMembers = fetched.filter(Boolean)
      setFamily(familyData)
      setMembers(freshMembers)
    } catch (error) {
      if (!background) showToast(error.message || 'Failed to load combined product', 'error')
    } finally {
      if (!background) setLoading(false)
    }
  }

  useEffect(() => {
    if (show && familyId) {
      const cached = familyCache.get(familyId)
      if (cached) {
        // Show the last-known state immediately, then quietly refresh in the background so it
        // doesn't drift stale — no loading spinner on this path.
        setFamily(cached.family)
        setMembers(cached.members)
        loadFamily({ background: true })
      } else {
        loadFamily()
      }
    }
    if (!show) {
      setFamily(null)
      setMembers([])
      setExpandedIndices(new Set())
      setSearchQuery('')
      setSearchResults([])
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [show, familyId])

  // Keep the cache in sync with every local edit (field saves, add/remove member, image
  // changes) so reopening this family later reflects the latest state, not the first load.
  useEffect(() => {
    if (show && familyId && family) {
      familyCache.set(familyId, { family, members })
    }
  }, [show, familyId, family, members])

  const toggleExpanded = (index) => {
    setExpandedIndices((prev) => {
      const next = new Set(prev)
      if (next.has(index)) {
        next.delete(index)
      } else {
        next.add(index)
      }
      return next
    })
  }

  const persistFamilyField = async (field, value) => {
    setAutoSaveStatus('saving')
    try {
      await apiClient.updateProductFamily(familyId, { [field]: value })
      apiClient.clearCache()
      setAutoSaveStatus('saved')
      setTimeout(() => setAutoSaveStatus('idle'), 2000)
    } catch (error) {
      console.error('Failed to save combined product change:', error)
      showToast(error.message || 'Failed to save automatically', 'warning')
      setAutoSaveStatus('pending')
    }
  }

  const handleFamilyFieldChange = (field, value) => {
    setFamily((prev) => (prev ? { ...prev, [field]: value } : prev))
    pendingFamilyFieldRefs.current[field] = { field, value }
    clearTimeout(familyFieldTimerRefs.current[field])
    familyFieldTimerRefs.current[field] = setTimeout(() => {
      delete pendingFamilyFieldRefs.current[field]
      persistFamilyField(field, value)
    }, AUTOSAVE_DEBOUNCE_MS)
  }

  const persistMemberField = async (sku, field, rawValue) => {
    const productField = MEMBER_FIELD_TO_PRODUCT_FIELD[field]
    if (!productField) return
    let payloadValue
    if (productField === 'pa') {
      payloadValue = toFloatOrNull(rawValue)
    } else if (productField === 'barcode') {
      payloadValue = rawValue ? [rawValue] : []
    } else if (productField === 'stock') {
      payloadValue = parseInt(rawValue, 10) || 0
    } else {
      payloadValue = rawValue
    }
    setAutoSaveStatus('saving')
    try {
      await apiClient.updateProduct(sku, { [productField]: payloadValue })
      apiClient.clearCache()
      setAutoSaveStatus('saved')
      setTimeout(() => setAutoSaveStatus('idle'), 2000)
    } catch (error) {
      console.error(`Failed to save ${field} for ${sku}:`, error)
      showToast(error.message || 'Failed to save automatically', 'warning')
      setAutoSaveStatus('pending')
    }
  }

  const handleMemberFieldChange = (sku, field, value) => {
    setMembers((prev) => prev.map((m) => (m.sku === sku ? { ...m, [field === 'price' ? 'pa' : field]: value } : m)))
    const key = `${sku}:${field}`
    pendingMemberFieldRefs.current[key] = { sku, field, value }
    clearTimeout(memberFieldTimerRefs.current[key])
    memberFieldTimerRefs.current[key] = setTimeout(() => {
      delete pendingMemberFieldRefs.current[key]
      persistMemberField(sku, field, value)
    }, AUTOSAVE_DEBOUNCE_MS)
  }

  const flushPending = () => {
    const pendingFamilySaves = Object.values(pendingFamilyFieldRefs.current)
    pendingFamilyFieldRefs.current = {}
    pendingFamilySaves.forEach(({ field, value }) => {
      clearTimeout(familyFieldTimerRefs.current[field])
      persistFamilyField(field, value)
    })
    const pendingMemberSaves = Object.values(pendingMemberFieldRefs.current)
    pendingMemberFieldRefs.current = {}
    pendingMemberSaves.forEach(({ sku, field, value }) => {
      clearTimeout(memberFieldTimerRefs.current[`${sku}:${field}`])
      persistMemberField(sku, field, value)
    })
  }

  const handleHide = () => {
    flushPending()
    onHide()
  }

  const handleRemoveMember = async (sku) => {
    const removedIndex = members.findIndex((m) => m.sku === sku)
    const removedMember = members[removedIndex]

    // Optimistic: drop the row immediately, persist in the background, roll back on failure.
    setMembers((prev) => prev.filter((m) => m.sku !== sku))
    setFamily((prev) => (
      prev ? { ...prev, member_skus: (prev.member_skus || []).filter((s) => s !== sku) } : prev
    ))

    try {
      await apiClient.removeProductFamilyMember(familyId, sku)
      apiClient.clearCache()
      if (onSave) onSave()
    } catch (error) {
      showToast(error.message || `Failed to remove ${sku}`, 'error')
      if (removedMember) {
        setMembers((prev) => {
          const next = [...prev]
          next.splice(Math.min(removedIndex, next.length), 0, removedMember)
          return next
        })
        setFamily((prev) => (
          prev ? { ...prev, member_skus: [...(prev.member_skus || []), sku] } : prev
        ))
      }
    }
  }

  const handleDisband = async () => {
    if (!window.confirm('Disband this combined product? Every variant becomes its own standalone product again.')) {
      return
    }
    try {
      await apiClient.deleteProductFamily(familyId)
      apiClient.clearCache()
      familyCache.delete(familyId)
      showToast('Combined product disbanded', 'success')
      if (onSave) onSave()
      onHide()
    } catch (error) {
      showToast(error.message || 'Failed to disband combined product', 'error')
    }
  }

  const handleMemberImageUpload = async (sku, files) => {
    const selected = Array.from(files || [])
    if (selected.length === 0) return
    try {
      setUploadingSku(sku)
      const base64Images = await Promise.all(selected.map(fileToBase64))
      const response = await apiClient.uploadProductGalleryImages(sku, base64Images)
      const uploadedUrls = response?.uploaded_urls || []
      if (uploadedUrls.length > 0) {
        setMembers((prev) => prev.map((m) => (
          m.sku === sku
            ? { ...m, ecommerce_images: [...(m.ecommerce_images || []), ...uploadedUrls.map((url) => ({ url, alt_text: null }))] }
            : m
        )))
      }
    } catch (error) {
      showToast(error.message || 'Failed to upload image', 'error')
    } finally {
      setUploadingSku(null)
    }
  }

  const handleMemberImageRemove = async (sku, imageUrl) => {
    setMembers((prev) => prev.map((m) => (
      m.sku === sku ? { ...m, ecommerce_images: (m.ecommerce_images || []).filter((img) => (typeof img === 'string' ? img : img.url) !== imageUrl) } : m
    )))
    try {
      await apiClient.deleteProductImages(sku, [imageUrl])
      apiClient.clearCache()
    } catch (error) {
      console.warn(`Failed to delete image for ${sku}:`, error)
    }
  }

  useEffect(() => {
    const query = searchQuery.trim()
    if (!query) {
      setSearchResults([])
      setSearching(false)
      return
    }
    setSearching(true)
    clearTimeout(searchDebounceRef.current)
    searchDebounceRef.current = setTimeout(async () => {
      try {
        const response = await apiClient.getProducts({ search: query, page: 1, per_page: 20 })
        // Exclude this family's own products so it can't add itself: authoritative member list
        // from the backend, the fetched member rows, and the product that was opened.
        const excludedSkus = new Set([...(family?.member_skus || []), ...members.map((m) => m.sku)])
        if (currentSku) excludedSkus.add(currentSku)
        const candidates = (response?.products || []).filter((p) => (
          // Families/host products can't be added as a variant. Guard on the `family-` SKU
          // prefix too, since search results don't always carry the `is_family` flag.
          !p.is_family
          && !String(p.sku || '').startsWith('family-')
          && !p.family_id
          && !excludedSkus.has(p.sku)
        ))
        candidates.sort((a, b) => matchScore(a, query) - matchScore(b, query))
        setSearchResults(candidates.slice(0, 8))
      } catch (error) {
        console.warn('Product search failed:', error)
        setSearchResults([])
      } finally {
        setSearching(false)
      }
    }, SEARCH_DEBOUNCE_MS)
    return () => clearTimeout(searchDebounceRef.current)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchQuery, members, family, currentSku])

  const handleAddMember = async (product) => {
    // Synchronous guard: a fast double-click fires two onMouseDown handlers before
    // setAddingMember re-renders, so the state flag alone can't dedupe. Also skip if the
    // product is already a member.
    if (addingMemberRef.current) return
    if (members.some((m) => m.sku === product.sku) || (family?.member_skus || []).includes(product.sku)) {
      return
    }
    addingMemberRef.current = true
    try {
      setAddingMember(true)
      await apiClient.addProductFamilyMember(familyId, product.sku)
      apiClient.clearCache()
      setMembers((prev) => [...prev, product])
      setFamily((prev) => (
        prev ? { ...prev, member_skus: [...(prev.member_skus || []), product.sku] } : prev
      ))
      setSearchQuery('')
      setSearchResults([])
      setShowSearchResults(false)
      if (onSave) onSave()
    } catch (error) {
      showToast(error.message || `Failed to add ${product.sku}`, 'error')
    } finally {
      addingMemberRef.current = false
      setAddingMember(false)
    }
  }

  // The category modal persists to the one product it's given (categoryPrimarySku, below); this
  // then mirrors that category onto the family doc and every other member, so the whole combined
  // product stays on one category.
  const categoryPrimarySku = members[0]?.sku || (family?.member_skus || [])[0] || null

  const handleCategoryChange = async (response) => {
    const categoryId = response?.category_id ?? null
    const categoryPath = response?.category_path ?? ''
    setFamily((prev) => (
      prev ? { ...prev, category_id: categoryId, category_path: categoryPath } : prev
    ))
    setMembers((prev) => prev.map((m) => ({ ...m, category_id: categoryId, categorie: categoryPath })))
    setShowCategoryModal(false)
    setAutoSaveStatus('saving')
    try {
      await apiClient.updateProductFamily(familyId, {
        category_id: categoryId,
        category_path: categoryPath,
      })
      const others = (family?.member_skus || []).filter((s) => s !== categoryPrimarySku)
      await Promise.all(
        others.map((s) => (
          apiClient.updateProductCategoryManual(s, categoryId).catch((err) => {
            console.warn(`Failed to apply category to ${s}:`, err)
          })
        ))
      )
      apiClient.clearCache()
      setAutoSaveStatus('saved')
      setTimeout(() => setAutoSaveStatus('idle'), 2000)
      if (onSave) onSave()
    } catch (error) {
      console.error('Failed to save family category:', error)
      showToast(error.message || 'Failed to update category', 'warning')
      setAutoSaveStatus('pending')
    }
  }

  const headerImage = firstImageUrl(family) || (members[0] ? firstImageUrl(members[0]) : null)

  return (
    <Modal show={show} onHide={handleHide} size="xl">
      <Modal.Header closeButton>
        <Modal.Title className="d-flex align-items-center gap-2">
          {headerImage && (
            <img
              src={withCacheBuster(headerImage)}
              alt=""
              style={{ width: '32px', height: '32px', objectFit: 'cover', borderRadius: '4px' }}
            />
          )}
          {family?.title || 'Combined Product'}
          <Badge bg="primary">{members.length} variants</Badge>
        </Modal.Title>
      </Modal.Header>
      <Modal.Body style={{ maxHeight: '70vh', overflowY: 'auto' }}>
        {loading || !family ? (
          <div className="text-center py-5">
            <Spinner animation="border" role="status" />
          </div>
        ) : (
          <>
            <div className="modal-section-header">Basic Information</div>
            <Row>
              <Col md={6}>
                <Form.Group className="mb-2">
                  <Form.Label>Title</Form.Label>
                  <Form.Control
                    type="text"
                    value={family.title || ''}
                    onChange={(e) => handleFamilyFieldChange('title', e.target.value)}
                  />
                </Form.Group>
              </Col>
              <Col md={3}>
                <Form.Group className="mb-2">
                  <Form.Label>Brand</Form.Label>
                  <Form.Control
                    type="text"
                    value={family.vendor || ''}
                    onChange={(e) => handleFamilyFieldChange('vendor', e.target.value)}
                  />
                  <Form.Text className="text-muted">Brand shown on the combined Shopify product.</Form.Text>
                </Form.Group>
              </Col>
              <Col md={3}>
                <Form.Group className="mb-2">
                  <Form.Label>Option Name</Form.Label>
                  <Form.Select
                    value={family.variant_option_name || ''}
                    onChange={(e) => handleFamilyFieldChange('variant_option_name', e.target.value)}
                  >
                    <option value="" disabled hidden>Select...</option>
                    <option value="Size">Size</option>
                    <option value="Bundle">Bundle</option>
                  </Form.Select>
                  <Form.Text className="text-muted">Label above the variant picker on Shopify.</Form.Text>
                </Form.Group>
              </Col>
            </Row>
            <Row>
              <Col md={12}>
                <Form.Group className="mb-2">
                  <Form.Label>Category</Form.Label>
                  <div className="d-flex gap-2 align-items-center">
                    <Form.Control
                      type="text"
                      value={family.category_path || 'No category assigned'}
                      disabled
                      readOnly
                    />
                    <Button
                      variant="outline-primary"
                      className="flex-shrink-0"
                      disabled={!categoryPrimarySku}
                      onClick={() => setShowCategoryModal(true)}
                    >
                      <i className="bi bi-folder-plus me-1"></i> Manage Category
                    </Button>
                  </div>
                  <Form.Text className="text-muted">
                    Applies to the combined product and every variant in it.
                  </Form.Text>
                </Form.Group>
              </Col>
            </Row>
            <Form.Group className="mb-3">
              <Form.Label>Description</Form.Label>
              <Form.Control
                as="textarea"
                rows={3}
                value={family.desc_html || ''}
                onChange={(e) => handleFamilyFieldChange('desc_html', e.target.value)}
              />
            </Form.Group>

            <div className="modal-section-header">Variants ({members.length})</div>
            <div className="d-flex flex-column gap-2 mb-3">
              {members.map((member, index) => {
                const isExpanded = expandedIndices.has(index)
                const thumbnailUrl = firstImageUrl(member)
                const value = member.title || member.measurement || member.sku
                const barcodeValue = Array.isArray(member.barcode) ? (member.barcode[0] || '') : (member.barcode || '')
                return (
                  <div key={member.sku} className="border rounded">
                    <div
                      className="d-flex align-items-center gap-2 p-2"
                      style={{ cursor: 'pointer' }}
                      onClick={() => toggleExpanded(index)}
                    >
                      {thumbnailUrl ? (
                        <img
                          src={withCacheBuster(thumbnailUrl)}
                          alt=""
                          style={{ width: '36px', height: '36px', objectFit: 'cover', borderRadius: '4px', flexShrink: 0 }}
                        />
                      ) : (
                        <div
                          className="d-flex align-items-center justify-content-center bg-secondary bg-opacity-25 rounded"
                          style={{ width: '36px', height: '36px', flexShrink: 0 }}
                        >
                          <i className="bi bi-image text-muted"></i>
                        </div>
                      )}
                      <span
                        className="text-truncate text-primary"
                        style={{ flex: '0 1 auto', minWidth: 0 }}
                        title={`Open ${value}`}
                        onClick={(e) => {
                          e.stopPropagation()
                          onOpenProduct && onOpenProduct(member.sku)
                        }}
                      >
                        {value}
                      </span>
                      <div className="flex-grow-1" style={{ minWidth: 0 }} />
                      {member.measurement && (
                        <Badge bg="primary" className="flex-shrink-0">{member.measurement}</Badge>
                      )}
                      {member.weight ? (
                        <Badge bg="primary" className="flex-shrink-0">{member.weight}g</Badge>
                      ) : null}
                      <Badge bg="secondary" className="flex-shrink-0">{member.sku}</Badge>
                      <Badge bg={member.stock > 0 ? 'success' : 'danger'} className="flex-shrink-0">
                        Stock: {member.stock ?? 0}
                      </Badge>
                      <i className={`bi bi-chevron-${isExpanded ? 'up' : 'down'} flex-shrink-0 text-muted`}></i>
                      <Button
                        type="button"
                        variant="link"
                        size="sm"
                        className="flex-shrink-0 p-0"
                        onClick={(e) => {
                          e.stopPropagation()
                          onOpenProduct && onOpenProduct(member.sku)
                        }}
                        title="Open this product's edit page"
                      >
                        <i className="bi bi-pencil"></i>
                      </Button>
                      <Button
                        type="button"
                        variant="link"
                        size="sm"
                        className="flex-shrink-0 p-0 text-danger"
                        onClick={(e) => {
                          e.stopPropagation()
                          handleRemoveMember(member.sku)
                        }}
                        title="Remove from combined product"
                      >
                        <i className="bi bi-trash"></i>
                      </Button>
                    </div>

                    {isExpanded && (
                      <div className="p-3 border-top" onClick={(e) => e.stopPropagation()}>
                        <Row>
                          <Col md={3}>
                            <Form.Group className="mb-2">
                              <Form.Label>Value</Form.Label>
                              <Form.Control
                                type="text"
                                placeholder="e.g. 50ml"
                                value={member.measurement || ''}
                                onChange={(e) => handleMemberFieldChange(member.sku, 'measurement', e.target.value)}
                              />
                            </Form.Group>
                          </Col>
                          <Col md={3}>
                            <Form.Group className="mb-2">
                              <Form.Label>Barcode</Form.Label>
                              <Form.Control
                                type="text"
                                value={barcodeValue}
                                onChange={(e) => handleMemberFieldChange(member.sku, 'barcode', e.target.value)}
                              />
                            </Form.Group>
                          </Col>
                          <Col md={3}>
                            <Form.Group className="mb-2">
                              <Form.Label>Stock</Form.Label>
                              <Form.Control
                                type="number"
                                min="0"
                                value={member.stock ?? 0}
                                onChange={(e) => handleMemberFieldChange(member.sku, 'stock', e.target.value)}
                              />
                            </Form.Group>
                          </Col>
                          <Col md={3}>
                            <Form.Group className="mb-2">
                              <Form.Label>Price</Form.Label>
                              <Form.Control
                                type="number"
                                step="0.01"
                                min="0"
                                value={member.pa ?? ''}
                                onChange={(e) => handleMemberFieldChange(member.sku, 'price', e.target.value)}
                              />
                            </Form.Group>
                          </Col>
                        </Row>
                        <Form.Group className="mb-2">
                          <Form.Label>Images</Form.Label>
                          <div className="d-flex flex-wrap gap-2 align-items-center">
                            {(member.ecommerce_images || []).map((img) => {
                              const url = typeof img === 'string' ? img : img.url
                              return (
                                <div key={url} style={{ position: 'relative' }}>
                                  <img
                                    src={withCacheBuster(url)}
                                    alt=""
                                    style={{ width: '70px', height: '70px', objectFit: 'cover', borderRadius: '4px' }}
                                  />
                                  <Button
                                    variant="danger"
                                    size="sm"
                                    style={{ position: 'absolute', top: 0, right: 0, padding: '0 4px' }}
                                    onClick={() => handleMemberImageRemove(member.sku, url)}
                                  >
                                    <i className="bi bi-x"></i>
                                  </Button>
                                </div>
                              )
                            })}
                            <Button
                              type="button"
                              variant="outline-primary"
                              size="sm"
                              disabled={uploadingSku === member.sku}
                              onClick={() => fileInputRefs.current[member.sku]?.click()}
                            >
                              {uploadingSku === member.sku ? 'Uploading...' : (
                                <><i className="bi bi-upload me-1"></i> Upload</>
                              )}
                            </Button>
                            <input
                              ref={(el) => { fileInputRefs.current[member.sku] = el }}
                              type="file"
                              accept="image/*"
                              multiple
                              style={{ display: 'none' }}
                              onChange={(e) => {
                                handleMemberImageUpload(member.sku, e.target.files)
                                e.target.value = ''
                              }}
                            />
                          </div>
                        </Form.Group>
                      </div>
                    )}
                  </div>
                )
              })}
            </div>

            <div style={{ position: 'relative', maxWidth: '420px' }}>
              <Form.Control
                type="text"
                size="sm"
                placeholder="Search by SKU, title, or barcode to add a variant..."
                value={searchQuery}
                disabled={addingMember}
                onChange={(e) => {
                  setSearchQuery(e.target.value)
                  setShowSearchResults(true)
                }}
                onFocus={() => setShowSearchResults(true)}
                onBlur={() => setTimeout(() => setShowSearchResults(false), 150)}
              />
              {showSearchResults && searchQuery.trim() && (
                <div
                  className="border rounded shadow-sm bg-body"
                  style={{ position: 'absolute', top: '100%', left: 0, right: 0, zIndex: 20, maxHeight: '280px', overflowY: 'auto' }}
                >
                  {searching && <div className="p-2 text-muted small">Searching...</div>}
                  {!searching && searchResults.length === 0 && (
                    <div className="p-2 text-muted small">No matching products found</div>
                  )}
                  {!searching && searchResults.map((product) => {
                    const thumb = firstImageUrl(product)
                    return (
                      <div
                        key={product.sku}
                        className="d-flex align-items-center gap-2 p-2 border-bottom"
                        style={{ cursor: 'pointer' }}
                        onMouseDown={(e) => {
                          e.preventDefault()
                          handleAddMember(product)
                        }}
                      >
                        {thumb ? (
                          <img
                            src={withCacheBuster(thumb)}
                            alt=""
                            style={{ width: '32px', height: '32px', objectFit: 'cover', borderRadius: '4px', flexShrink: 0 }}
                          />
                        ) : (
                          <div
                            className="d-flex align-items-center justify-content-center bg-secondary bg-opacity-25 rounded"
                            style={{ width: '32px', height: '32px', flexShrink: 0 }}
                          >
                            <i className="bi bi-image text-muted small"></i>
                          </div>
                        )}
                        <div className="flex-grow-1 text-truncate">
                          <div className="text-truncate">{product.title || <span className="text-muted">Untitled</span>}</div>
                          <div className="small text-muted text-truncate">{product.sku}</div>
                        </div>
                      </div>
                    )
                  })}
                </div>
              )}
            </div>
          </>
        )}
      </Modal.Body>
      <Modal.Footer>
        <div className="d-flex align-items-center gap-2 me-auto">
          {autoSaveStatus === 'pending' && <span className="text-muted small">Unsaved changes…</span>}
          {autoSaveStatus === 'saving' && <span className="text-muted small">Saving…</span>}
          {autoSaveStatus === 'saved' && <span className="text-success small">Saved</span>}
        </div>
        <Button variant="outline-danger" onClick={handleDisband}>
          Disband Combined Product
        </Button>
        <Button variant="secondary" onClick={handleHide}>
          Close
        </Button>
      </Modal.Footer>

      <CategoryManagementModal
        show={showCategoryModal}
        onHide={() => setShowCategoryModal(false)}
        productSku={categoryPrimarySku}
        currentCategory={family?.category_path}
        currentCategoryId={family?.category_id}
        onCategoryChange={handleCategoryChange}
      />
    </Modal>
  )
}

export default ProductFamilyModal
