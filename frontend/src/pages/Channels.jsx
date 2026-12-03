import React, { useState, useEffect, useRef } from 'react'
import { Container, Row, Col, Button, Card, Form, Modal, Table, Badge, Pagination } from 'react-bootstrap'
import useChannels from '../hooks/useChannels'
import { useAuth } from '../contexts/AuthContext'
import { useApp } from '../contexts/AppContext'
import apiClient from '../services/api'
import CommissionsModal from '../components/modals/CommissionsModal'
import ExportChannelsModal from '../components/modals/ExportChannelsModal'
import { getCountryFlag, searchCountries } from '../utils/countryUtils'
import { validatePriceFormula } from '../utils/priceFormulaValidation'

function Channels() {
  const {
    channels,
    loading,
    searchTerm,
    setSearchTerm,
    createChannel,
    updateChannel,
    deleteChannel,
  } = useChannels()
  
  const { hasPermission } = useAuth()
  const { showToast } = useApp()
  
  // Role-based permissions
  // super_admin: view, add, edit, delete
  // editor: view, add (no edit, delete)
  // viewer/contributor: view only
  const canAdd = hasPermission('super_admin') || hasPermission('editor')
  const canEdit = hasPermission('super_admin')
  const canDelete = hasPermission('super_admin')

  const [showModal, setShowModal] = useState(false)
  const [showBrandAuthModal, setShowBrandAuthModal] = useState(false)
  const [showCommissionsModal, setShowCommissionsModal] = useState(false)
  const [editingChannel, setEditingChannel] = useState(null)
  const [currentChannelForAuth, setCurrentChannelForAuth] = useState(null)
  const [currentChannelForCommissions, setCurrentChannelForCommissions] = useState(null)
  const [showExportModal, setShowExportModal] = useState(false)
  const [allBrands, setAllBrands] = useState([])
  const [brandAuthorizations, setBrandAuthorizations] = useState({})
  const [formData, setFormData] = useState({
    name: '',
    description: '',
    country: '',
    provider: '',
    min_price_formula: '',
    max_price_formula: '',
  })
  const [imageFile, setImageFile] = useState(null)
  const [imagePreview, setImagePreview] = useState(null)
  const [formulaFieldErrors, setFormulaFieldErrors] = useState({
    min_price_formula: '',
    max_price_formula: '',
  })
  const [channelCreateFieldErrors, setChannelCreateFieldErrors] = useState({
    name: '',
    country: '',
  })
  
  const [savingChannel, setSavingChannel] = useState(false)
  const [loadingBrands, setLoadingBrands] = useState(false)
  const [savingBrandAuth, setSavingBrandAuth] = useState(false)

  const [countrySearchTerm, setCountrySearchTerm] = useState('')
  const [showCountryDropdown, setShowCountryDropdown] = useState(false)
  const [filteredCountries, setFilteredCountries] = useState([])
  const countryDropdownRef = useRef(null)

  const [currentPage, setCurrentPage] = useState(1)
  const itemsPerPage = 12

  useEffect(() => {
    if (showBrandAuthModal && currentChannelForAuth) {
      loadBrands()
    }
  }, [showBrandAuthModal, currentChannelForAuth])

  useEffect(() => {
    const results = searchCountries(countrySearchTerm)
    setFilteredCountries(results)
  }, [countrySearchTerm])

  useEffect(() => {
    const handleClickOutside = (event) => {
      if (countryDropdownRef.current && !countryDropdownRef.current.contains(event.target)) {
        setShowCountryDropdown(false)
      }
    }

    if (showCountryDropdown) {
      document.addEventListener('mousedown', handleClickOutside)
    }

    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
    }
  }, [showCountryDropdown])

  const loadBrands = async () => {
    try {
      setLoadingBrands(true)
      const response = await apiClient.getBrands({ limit: 10000 })
      if (response?.brands) {
        setAllBrands(response.brands)
        const authorizedBrands = currentChannelForAuth?.authorized_brands || []
        const authState = {}
        response.brands.forEach(brand => {
          authState[brand.id] = authorizedBrands.includes(brand.id)
        })
        setBrandAuthorizations(authState)
      }
    } catch (error) {
      console.error('Failed to load brands:', error)
      showToast('Failed to load brands', 'error')
    } finally {
      setLoadingBrands(false)
    }
  }

  const handleAdd = () => {
    setEditingChannel(null)
    setFormData({
      name: '',
      description: '',
      country: '',
      provider: '',
      min_price_formula: '',
      max_price_formula: '',
    })
    setImageFile(null)
    setImagePreview(null)
    setCountrySearchTerm('')
    setShowCountryDropdown(false)
    setFormulaFieldErrors({ min_price_formula: '', max_price_formula: '' })
    setChannelCreateFieldErrors({ name: '', country: '' })
    setShowModal(true)
  }

  const handleEdit = (channel) => {
    setEditingChannel(channel)
    setFormData({
      name: channel.name || '',
      description: channel.description || '',
      country: channel.country || '',
      provider: channel.provider || '',
      min_price_formula: channel.min_price_formula || '',
      max_price_formula: channel.max_price_formula || '',
    })
    setImagePreview(channel.image_url || null)
    setImageFile(null)
    setCountrySearchTerm('')
    setShowCountryDropdown(false)
    setFormulaFieldErrors({ min_price_formula: '', max_price_formula: '' })
    setChannelCreateFieldErrors({ name: '', country: '' })
    setShowModal(true)
  }

  const handleDelete = async (channel) => {
    if (window.confirm(`Are you sure you want to delete channel "${channel.name}"?`)) {
      try {
        await deleteChannel(channel.id)
      } catch (error) {
        // Error already handled in hook
      }
    }
  }

  const handleImageChange = (e) => {
    const file = e.target.files?.[0]
    if (file) {
      if (!file.type.startsWith('image/')) {
        showToast('Please select a valid image file', 'error')
        return
      }
      setImageFile(file)
      const reader = new FileReader()
      reader.onload = (e) => setImagePreview(e.target.result)
      reader.readAsDataURL(file)
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (editingChannel) {
      const minR = validatePriceFormula(formData.min_price_formula)
      const maxR = validatePriceFormula(formData.max_price_formula)
      if (!minR.valid || !maxR.valid) {
        setFormulaFieldErrors({
          min_price_formula: minR.valid ? '' : minR.error || 'Invalid formula',
          max_price_formula: maxR.valid ? '' : maxR.error || 'Invalid formula',
        })
        showToast(
          (!minR.valid ? minR.error : maxR.error) || 'Invalid price formula',
          'error',
        )
        return
      }
      setFormulaFieldErrors({ min_price_formula: '', max_price_formula: '' })
    }
    if (!editingChannel) {
      const nameTrim = (formData.name || '').trim()
      const countryTrim = (formData.country || '').trim()
      if (!nameTrim || !countryTrim) {
        setChannelCreateFieldErrors({
          name: !nameTrim ? 'Name is required' : '',
          country: !countryTrim ? 'Country is required' : '',
        })
        showToast('Name and country are required to create a channel', 'error')
        return
      }
      setChannelCreateFieldErrors({ name: '', country: '' })
    }
    try {
      setSavingChannel(true)
      const { min_price_formula, max_price_formula, ...createFields } = formData
      const channelData = editingChannel
        ? {
            ...formData,
            provider: formData.provider || null,
          }
        : {
            ...createFields,
            name: (formData.name || '').trim(),
            country: (formData.country || '').trim(),
            ...(formData.provider ? { provider: formData.provider } : {}),
          }

      if (imageFile) {
        const reader = new FileReader()
        const base64Image = await new Promise((resolve, reject) => {
          reader.onload = () => resolve(reader.result)
          reader.onerror = reject
          reader.readAsDataURL(imageFile)
        })
        channelData.image = base64Image
      }
      
      if (editingChannel) {
        await updateChannel(editingChannel.id, channelData)
      } else {
        await createChannel(channelData)
      }
      setShowModal(false)
    } catch (error) {
      // Error already handled in hook
    } finally {
      setSavingChannel(false)
    }
  }

  const handleChannelCardClick = (channel) => {
    if (canEdit) {
      setCurrentChannelForAuth(channel)
      setShowBrandAuthModal(true)
    }
  }

  const toggleBrandAuthorization = (brandId) => {
    setBrandAuthorizations(prev => ({
      ...prev,
      [brandId]: !prev[brandId]
    }))
  }

  const handleSaveBrandAuthorizations = async () => {
    if (!currentChannelForAuth) return
    
    try {
      setSavingBrandAuth(true)
      const authorizedBrands = Object.entries(brandAuthorizations)
        .filter(([_, authorized]) => authorized)
        .map(([brandId]) => brandId)
      
      await updateChannel(currentChannelForAuth.id, {
        authorized_brands: authorizedBrands
      })
      
      setShowBrandAuthModal(false)
      setCurrentChannelForAuth(null)
    } catch (error) {
      console.error('Failed to save brand authorizations:', error)
      showToast('Failed to save brand authorizations', 'error')
    } finally {
      setSavingBrandAuth(false)
    }
  }

  const handleOpenCommissions = (channel) => {
    setCurrentChannelForCommissions(channel)
    setShowCommissionsModal(true)
  }

  const handleSaveCommissions = async (commisionsData) => {
    if (!currentChannelForCommissions) return
    
    await updateChannel(currentChannelForCommissions.id, {
      commisions: commisionsData
    })
    // Don't close modal - let CommissionsModal handle refresh and stay open
  }

  const filteredChannels = channels.filter(channel => {
    const search = searchTerm.toLowerCase()
    return channel.name?.toLowerCase().includes(search) ||
           channel.description?.toLowerCase().includes(search)
  })

  useEffect(() => {
    setCurrentPage(1)
  }, [searchTerm])

  const totalPages = Math.ceil(filteredChannels.length / itemsPerPage)
  const startIndex = (currentPage - 1) * itemsPerPage
  const paginatedChannels = filteredChannels.slice(startIndex, startIndex + itemsPerPage)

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
              <i className="bi bi-shop me-2"></i>
              Sales Channels
            </h2>
            <div className="d-flex gap-2">
              <Button variant="outline-success" onClick={() => setShowExportModal(true)}>
                <i className="bi bi-download me-1"></i>
                Export
              </Button>
              {canAdd && (
                <Button variant="primary" onClick={handleAdd}>
                  <i className="bi bi-plus me-1"></i>
                  Add Channel
                </Button>
              )}
            </div>
          </div>
        </Col>
      </Row>

      <Row className="mb-3">
        <Col md={6}>
          <Form.Control
            type="text"
            placeholder="Search channels by name..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </Col>
      </Row>

      {loading ? (
        <Row>
          <Col xs={12}>
            <div className="text-center py-5">
              <div className="spinner-border text-primary" role="status">
                <span className="visually-hidden">Loading...</span>
              </div>
            </div>
          </Col>
        </Row>
      ) : filteredChannels.length === 0 ? (
        <Row>
          <Col xs={12}>
            <div className="text-center py-5">
              <i className="bi bi-shop text-muted" style={{ fontSize: '4rem' }}></i>
              <p className="text-muted">No channels found</p>
            </div>
          </Col>
        </Row>
      ) : (
        <Row id="channels-cards-container">
          {paginatedChannels.map((channel) => (
            <Col key={channel.id} md={4} lg={3} className="mb-4">
              <Card 
                className="channel-card h-100" 
                style={{ cursor: canEdit ? 'pointer' : 'default', position: 'relative' }}
                onClick={() => {
                  if (canEdit) {
                    handleChannelCardClick(channel)
                  }
                }}
              >
                <div className="channel-card-image" style={{ height: '200px', overflow: 'hidden', display: 'flex', alignItems: 'center', justifyContent: 'center', position: 'relative' }}>
                  {channel.image_url ? (
                    <img 
                      src={channel.image_url} 
                      alt={channel.name}
                      style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                      onError={(e) => {
                        e.target.style.display = 'none'
                        e.target.nextSibling.style.display = 'flex'
                      }}
                    />
                  ) : null}
                  <div className="channel-card-placeholder text-muted" style={{ display: channel.image_url ? 'none' : 'flex', alignItems: 'center', justifyContent: 'center', width: '100%', height: '100%', fontSize: '3rem' }}>
                    <i className="bi bi-shop"></i>
                  </div>
                  {(canEdit || canDelete) && (
                    <div className="channel-card-actions" onClick={(e) => e.stopPropagation()}>
                      {canEdit && (
                        <Button
                          variant="primary"
                          size="sm"
                          onClick={(e) => {
                            e.stopPropagation()
                            handleEdit(channel)
                          }}
                        >
                          <i className="bi bi-pencil"></i> Edit
                        </Button>
                      )}
                      {canDelete && (
                        <Button
                          variant="danger"
                          size="sm"
                          onClick={(e) => {
                            e.stopPropagation()
                            handleDelete(channel)
                          }}
                        >
                          <i className="bi bi-trash"></i>
                        </Button>
                      )}
                    </div>
                  )}
                </div>
                <Card.Body>
                  <Card.Title className="channel-card-title">{channel.name}</Card.Title>
                  <Card.Text className="channel-card-description d-flex flex-column gap-1">
                    <span className="d-flex align-items-center">
                      {channel.country ? (
                        <>
                          <span style={{ fontSize: '1.5rem', marginRight: '0.5rem' }}>{getCountryFlag(channel.country)}</span>
                          <span>{channel.country}</span>
                        </>
                      ) : (
                        <span className="text-muted">No country set</span>
                      )}
                    </span>
                    {channel.provider ? (
                      <Badge bg="secondary" className="align-self-start text-capitalize">
                        {channel.provider}
                      </Badge>
                    ) : null}
                  </Card.Text>
                </Card.Body>
              </Card>
            </Col>
          ))}
        </Row>
      )}

      {/* Pagination */}
      {!loading && filteredChannels.length > itemsPerPage && (
        <Row className="mt-3">
          <Col xs={12} className="d-flex justify-content-between align-items-center">
            <small className="text-muted">
              Showing {startIndex + 1}-{Math.min(startIndex + itemsPerPage, filteredChannels.length)} of {filteredChannels.length} channels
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
          </Col>
        </Row>
      )}

      {/* Add/Edit Channel Modal */}
      <Modal show={showModal} onHide={() => !savingChannel && setShowModal(false)} size="lg">
        <Modal.Header closeButton>
          <Modal.Title>{editingChannel ? 'Edit Channel' : 'Add Channel'}</Modal.Title>
        </Modal.Header>
        <Form onSubmit={handleSubmit}>
          <Modal.Body>
            <Form.Group className="mb-3">
              <Form.Label>Channel Image</Form.Label>
              <div className="mb-2">
                <Button
                  variant="outline-primary"
                  size="sm"
                  onClick={() => document.getElementById('channel-image-input')?.click()}
                  disabled={savingChannel}
                >
                  <i className="bi bi-upload"></i> Upload Image
                </Button>
                <input
                  id="channel-image-input"
                  type="file"
                  accept="image/*"
                  className="d-none"
                  onChange={handleImageChange}
                />
              </div>
              {imagePreview && (
                <div className="mt-2">
                  <img 
                    src={imagePreview} 
                    alt="Preview" 
                    style={{ maxWidth: '200px', maxHeight: '200px', objectFit: 'cover' }}
                  />
                </div>
              )}
            </Form.Group>
            {editingChannel && (
              <Form.Group className="mb-3">
                <Form.Label>Category Commissions</Form.Label>
                <div>
                  <Button
                    variant="outline-info"
                    size="sm"
                    onClick={() => handleOpenCommissions(editingChannel)}
                    disabled={savingChannel}
                  >
                    <i className="bi bi-percent me-1"></i>
                    Manage Category Commissions
                  </Button>
                </div>
              </Form.Group>
            )}
            <Form.Group className="mb-3">
              <Form.Label>
                Name{' '}
                {!editingChannel && (
                  <span className="text-danger" aria-hidden="true">
                    *
                  </span>
                )}
              </Form.Label>
              <Form.Control
                type="text"
                value={formData.name}
                onChange={(e) => {
                  setFormData({ ...formData, name: e.target.value })
                  if (channelCreateFieldErrors.name) {
                    setChannelCreateFieldErrors((prev) => ({ ...prev, name: '' }))
                  }
                }}
                isInvalid={!!channelCreateFieldErrors.name}
                disabled={savingChannel}
                aria-required={!editingChannel}
              />
              <Form.Control.Feedback type="invalid">{channelCreateFieldErrors.name}</Form.Control.Feedback>
            </Form.Group>
            <Form.Group className="mb-3">
              <Form.Label>Description</Form.Label>
              <Form.Control
                as="textarea"
                rows={3}
                value={formData.description}
                onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                disabled={savingChannel}
              />
            </Form.Group>
            <Form.Group className="mb-3">
              <Form.Label>Provider</Form.Label>
              <Form.Select
                value={formData.provider || ''}
                onChange={(e) => setFormData({ ...formData, provider: e.target.value })}
                disabled={savingChannel}
              >
                <option value="">Not set</option>
                <option value="shopify">Shopify</option>
                <option value="tiktok">TikTok</option>
                <option value="temu">Temu</option>
                <option value="amazon">Amazon</option>
              </Form.Select>
              <Form.Text className="text-muted">
                Marketplace integration for this channel (push product supports Shopify only today).
              </Form.Text>
            </Form.Group>
            <Form.Group className="mb-3">
              <Form.Label>
                Country{' '}
                {!editingChannel && (
                  <span className="text-danger" aria-hidden="true">
                    *
                  </span>
                )}
              </Form.Label>
              <div ref={countryDropdownRef} style={{ position: 'relative' }}>
                <div className="input-group">
                  {formData.country && (
                    <span className="input-group-text" style={{ fontSize: '1.2rem' }}>
                      {getCountryFlag(formData.country)}
                    </span>
                  )}
                  <Form.Control
                    type="text"
                    value={showCountryDropdown ? countrySearchTerm : formData.country}
                    onChange={(e) => {
                      setCountrySearchTerm(e.target.value)
                      if (!showCountryDropdown) setShowCountryDropdown(true)
                      if (channelCreateFieldErrors.country) {
                        setChannelCreateFieldErrors((prev) => ({ ...prev, country: '' }))
                      }
                    }}
                    onFocus={() => {
                      setShowCountryDropdown(true)
                      setCountrySearchTerm('')
                    }}
                    placeholder="Search and select a country..."
                    disabled={savingChannel}
                    autoComplete="off"
                    isInvalid={!!channelCreateFieldErrors.country}
                    aria-required={!editingChannel}
                  />
                  {formData.country && (
                    <Button
                      variant="outline-secondary"
                      onClick={() => {
                        setFormData({ ...formData, country: '' })
                        setCountrySearchTerm('')
                      }}
                      disabled={savingChannel}
                      title="Clear country"
                    >
                      <i className="bi bi-x-lg"></i>
                    </Button>
                  )}
                </div>
                {showCountryDropdown && (
                  <div 
                    className="border rounded bg-body shadow-sm" 
                    style={{
                      position: 'absolute',
                      top: '100%',
                      left: 0,
                      right: 0,
                      zIndex: 1050,
                      maxHeight: '200px',
                      overflowY: 'auto'
                    }}
                  >
                    {filteredCountries.length === 0 ? (
                      <div className="p-2 text-muted text-center">No countries found</div>
                    ) : (
                      filteredCountries.slice(0, 50).map(country => (
                        <div
                          key={country}
                          className="p-2 d-flex align-items-center"
                          style={{ cursor: 'pointer' }}
                          onClick={() => {
                            setFormData({ ...formData, country })
                            setShowCountryDropdown(false)
                            setCountrySearchTerm('')
                            setChannelCreateFieldErrors((prev) => ({ ...prev, country: '' }))
                          }}
                          onMouseEnter={(e) => e.currentTarget.classList.add('bg-secondary', 'bg-opacity-25')}
                          onMouseLeave={(e) => e.currentTarget.classList.remove('bg-secondary', 'bg-opacity-25')}
                        >
                          <span className="me-2" style={{ fontSize: '1.2rem' }}>{getCountryFlag(country)}</span>
                          <span>{country}</span>
                        </div>
                      ))
                    )}
                  </div>
                )}
              </div>
              {channelCreateFieldErrors.country ? (
                <div className="invalid-feedback d-block">{channelCreateFieldErrors.country}</div>
              ) : null}
            </Form.Group>
            {editingChannel && (
              <>
                <Form.Group className="mb-3">
                  <Form.Label>Minimum price formula</Form.Label>
                  <Form.Control
                    type="text"
                    value={formData.min_price_formula}
                    onChange={(e) => {
                      setFormData({ ...formData, min_price_formula: e.target.value })
                      if (formulaFieldErrors.min_price_formula) {
                        setFormulaFieldErrors((prev) => ({ ...prev, min_price_formula: '' }))
                      }
                    }}
                    placeholder="e.g. Price * (1 + VAT / 100)"
                    disabled={savingChannel}
                    isInvalid={!!formulaFieldErrors.min_price_formula}
                  />
                  <Form.Control.Feedback type="invalid">
                    {formulaFieldErrors.min_price_formula}
                  </Form.Control.Feedback>
                  <Form.Text className="text-muted d-block">
                    <span className="d-block mb-2">
                      Optional. Use only operators <code>+</code> <code>-</code> <code>*</code> <code>/</code> and
                      parentheses, plus decimal numbers and the variables below (names must match exactly).
                    </span>
                    <span className="d-block small text-muted mb-1">
                      At evaluation time each variable is a number (VAT and Commission are percentages):
                    </span>
                    <ul className="small mb-2 ps-3">
                      <li>
                        <strong>Price</strong> - buying / cost price from the product's{' '}
                        <code>pa</code> field in the database.
                      </li>
                      <li>
                        <strong>VAT</strong> - VAT rate as a percentage, from the product's taxonomy
                        category and this channel's country (same rules as elsewhere in the app, e.g. VAT by
                        category and country).
                      </li>
                      <li>
                        <strong>Commission</strong> - commission percentage for the product's category from
                        this channel's category commissions (see “Manage Category Commissions” above).
                      </li>
                    </ul>
                    <span className="d-block small">
                      Example: if VAT and Commission are percent values, use <code>VAT / 100</code> or{' '}
                      <code>Commission / 100</code> inside the formula where you mean a fraction of price.
                    </span>
                  </Form.Text>
                </Form.Group>
                <Form.Group className="mb-3">
                  <Form.Label>Maximum price formula</Form.Label>
                  <Form.Control
                    type="text"
                    value={formData.max_price_formula}
                    onChange={(e) => {
                      setFormData({ ...formData, max_price_formula: e.target.value })
                      if (formulaFieldErrors.max_price_formula) {
                        setFormulaFieldErrors((prev) => ({ ...prev, max_price_formula: '' }))
                      }
                    }}
                    placeholder="e.g. Price + (2 * Price * VAT / 100) + (Price * Commission / 100)"
                    disabled={savingChannel}
                    isInvalid={!!formulaFieldErrors.max_price_formula}
                  />
                  <Form.Control.Feedback type="invalid">
                    {formulaFieldErrors.max_price_formula}
                  </Form.Control.Feedback>
                  <Form.Text className="text-muted">
                    Same syntax and variable meanings as the minimum formula above.
                  </Form.Text>
                </Form.Group>
              </>
            )}
          </Modal.Body>
          <Modal.Footer>
            <Button variant="secondary" onClick={() => setShowModal(false)} disabled={savingChannel}>
              Cancel
            </Button>
            <Button variant="primary" type="submit" disabled={savingChannel}>
              {savingChannel ? (
                <>
                  <span className="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>
                  Saving...
                </>
              ) : (
                <>{editingChannel ? 'Update' : 'Create'} Channel</>
              )}
            </Button>
          </Modal.Footer>
        </Form>
      </Modal>

      {/* Brand Authorizations Modal */}
      <Modal show={showBrandAuthModal} onHide={() => !savingBrandAuth && setShowBrandAuthModal(false)} size="lg">
        <Modal.Header closeButton>
          <Modal.Title>
            Brand Authorizations - {currentChannelForAuth?.name}
          </Modal.Title>
        </Modal.Header>
        <Modal.Body style={{ maxHeight: '60vh', overflowY: 'auto' }}>
          {loadingBrands ? (
            <div className="text-center py-5">
              <div className="spinner-border text-primary" role="status">
                <span className="visually-hidden">Loading...</span>
              </div>
            </div>
          ) : (
            <Table striped hover>
              <thead>
                <tr>
                  <th>Brand Name</th>
                  <th className="text-end">Status</th>
                </tr>
              </thead>
              <tbody>
                {allBrands.map((brand) => (
                  <tr
                    key={brand.id}
                    style={{ cursor: savingBrandAuth ? 'not-allowed' : 'pointer', opacity: savingBrandAuth ? 0.6 : 1 }}
                    onClick={() => !savingBrandAuth && toggleBrandAuthorization(brand.id)}
                  >
                    <td>{brand.name}</td>
                    <td className="text-end">
                      <Badge bg={brandAuthorizations[brand.id] ? 'success' : 'danger'}>
                        {brandAuthorizations[brand.id] ? 'Authorized' : 'Not Authorized'}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </Modal.Body>
        <Modal.Footer>
          <Button variant="secondary" onClick={() => setShowBrandAuthModal(false)} disabled={savingBrandAuth}>
            Cancel
          </Button>
          <Button variant="primary" onClick={handleSaveBrandAuthorizations} disabled={loadingBrands || savingBrandAuth}>
            {savingBrandAuth ? (
              <>
                <span className="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>
                Saving...
              </>
            ) : (
              'Save Authorizations'
            )}
          </Button>
        </Modal.Footer>
      </Modal>

      {/* Commissions Modal */}
      <CommissionsModal
        show={showCommissionsModal}
        onHide={() => {
          setShowCommissionsModal(false)
          setCurrentChannelForCommissions(null)
        }}
        channel={currentChannelForCommissions}
        onSave={handleSaveCommissions}
      />

      <ExportChannelsModal
        show={showExportModal}
        onHide={() => setShowExportModal(false)}
      />
    </Container>
  )
}

export default Channels
