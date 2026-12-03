import React, { useState, useEffect, useRef } from 'react'
import { Container, Row, Col, Button, Card, Form, Modal, Table, Pagination } from 'react-bootstrap'
import useBrands from '../hooks/useBrands'
import { useApp } from '../contexts/AppContext'
import { useAuth } from '../contexts/AuthContext'
import apiClient from '../services/api'
import { getCountryFlag, searchCountries } from '../utils/countryUtils'
import ExportBrandsModal from '../components/modals/ExportBrandsModal'

function Brands() {
  const {
    brands,
    loading,
    searchTerm,
    setSearchTerm,
    createBrand,
    updateBrand,
    deleteBrand,
  } = useBrands()

  const { showToast, showLoading, hideLoading } = useApp()
  const { hasPermission } = useAuth()
  
  // Role-based permissions
  // super_admin: view, add, edit, delete
  // editor: view, add (no edit, delete)
  // viewer/contributor: view only
  const canAdd = hasPermission('super_admin') || hasPermission('editor')
  const canEdit = hasPermission('super_admin')
  const canDelete = hasPermission('super_admin')

  const [showExportModal, setShowExportModal] = useState(false)
  const [showModal, setShowModal] = useState(false)
  const [editingBrand, setEditingBrand] = useState(null)
  const [formData, setFormData] = useState({
    name: '',
    description: '',
  })
  const [euResponsible, setEuResponsible] = useState({
    company_name: '',
    mobile: '',
    email: '',
    address: {
      address_line_1: '',
      address_line_2: '',
      country_region: '',
      zip_code: '',
      state_city_town: '',
    },
  })
  const [logoFile, setLogoFile] = useState(null)
  const [logoUrl, setLogoUrl] = useState(null)
  const [imageFiles, setImageFiles] = useState([])
  const [imageUrls, setImageUrls] = useState([])
  const [existingImages, setExistingImages] = useState([])
  const [imagesToDelete, setImagesToDelete] = useState([])
  const [isVerified, setIsVerified] = useState(false)
  const [countrySearchTerm, setCountrySearchTerm] = useState('')
  const [showCountryDropdown, setShowCountryDropdown] = useState(false)
  const [filteredCountries, setFilteredCountries] = useState([])
  const countryDropdownRef = useRef(null)

  const [filterVerified, setFilterVerified] = useState('all') // 'all' | true | false
  const [filterEuCompany, setFilterEuCompany] = useState('all') // 'all' | 'has_name' | 'no_name'

  const [currentPage, setCurrentPage] = useState(1)
  const itemsPerPage = 10

  useEffect(() => {
    if (showModal && editingBrand) {
      setFormData({
        name: editingBrand.name || '',
        description: editingBrand.description || '',
      })
      setEuResponsible(editingBrand.eu_responsible || {
        company_name: '',
        mobile: '',
        email: '',
        address: {
          address_line_1: '',
          address_line_2: '',
          country_region: '',
          zip_code: '',
          state_city_town: '',
        },
      })
      setLogoUrl(editingBrand.logo_url || null)
      setLogoFile(null)
      setExistingImages(editingBrand.images || [])
      setImageUrls(editingBrand.images || [])
      setImageFiles([])
      setImagesToDelete([])
      setIsVerified(editingBrand.is_verified === true)
      setCountrySearchTerm('')
      setShowCountryDropdown(false)
    } else if (showModal && !editingBrand) {
      setFormData({ name: '', description: '' })
      setEuResponsible({
        company_name: '',
        mobile: '',
        email: '',
        address: {
          address_line_1: '',
          address_line_2: '',
          country_region: '',
          zip_code: '',
          state_city_town: '',
        },
      })
      setLogoFile(null)
      setLogoUrl(null)
      setImageFiles([])
      setImageUrls([])
      setExistingImages([])
      setImagesToDelete([])
      setIsVerified(false)
      setCountrySearchTerm('')
      setShowCountryDropdown(false)
    }
  }, [showModal, editingBrand])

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

  const handleAdd = () => {
    setEditingBrand(null)
    setShowModal(true)
  }

  const handleEdit = (brand) => {
    setEditingBrand(brand)
    setShowModal(true)
  }

  const handleDelete = async (brand) => {
    if (window.confirm(`Are you sure you want to delete brand "${brand.name}"?`)) {
      try {
        await deleteBrand(brand.id)
      } catch (error) {
        // Error already handled in hook
      }
    }
  }

  const handleLogoChange = (e) => {
    const file = e.target.files[0]
    if (file) {
      if (!file.type.startsWith('image/')) {
        showToast('Please select a valid image file', 'error')
        return
      }
      setLogoFile(file)
      const reader = new FileReader()
      reader.onload = (e) => {
        setLogoUrl(e.target.result)
      }
      reader.readAsDataURL(file)
      
      // If there was an existing logo, mark it for deletion
      if (editingBrand?.logo_url && editingBrand.logo_url !== e.target.result) {
        // Logo will be replaced, no need to explicitly delete
      }
    }
  }

  const handleRemoveLogo = () => {
    setLogoFile(null)
    if (editingBrand?.logo_url) {
      // Mark existing logo for deletion
      setLogoUrl(null)
    } else {
      setLogoUrl(null)
    }
  }

  const handleImagesChange = (e) => {
    const files = Array.from(e.target.files)
    const validFiles = files.filter(file => {
      if (!file.type.startsWith('image/')) {
        showToast(`${file.name} is not a valid image`, 'error')
        return false
      }
      return true
    })

    if (validFiles.length === 0) return

    setImageFiles(prev => [...prev, ...validFiles])

    validFiles.forEach(file => {
      const reader = new FileReader()
      reader.onload = (e) => {
        setImageUrls(prev => [...prev, e.target.result])
      }
      reader.readAsDataURL(file)
    })

    e.target.value = ''
  }

  const handleRemoveImage = (index, isExisting) => {
    if (isExisting) {
      const urlToRemove = existingImages[index]
      setExistingImages(prev => prev.filter((_, i) => i !== index))
      setImageUrls(prev => prev.filter((_, i) => i !== index))
      setImagesToDelete(prev => [...prev, urlToRemove])
    } else {
      const newIndex = index - existingImages.length
      setImageFiles(prev => prev.filter((_, i) => i !== newIndex))
      setImageUrls(prev => prev.filter((_, i) => i !== index))
    }
  }

  const fileToBase64 = (file) => {
    return new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(reader.result)
      reader.onerror = reject
      reader.readAsDataURL(file)
    })
  }

  const handleEuResponsibleChange = (e) => {
    const { name, value } = e.target
    if (name.startsWith('address_')) {
      const addressField = name.replace('address_', '')
      setEuResponsible(prev => ({
        ...prev,
        address: {
          ...prev.address,
          [addressField]: value
        }
      }))
    } else {
      setEuResponsible(prev => ({
        ...prev,
        [name]: value
      }))
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    try {
      showLoading(editingBrand ? 'Updating brand...' : 'Creating brand...')

      const brandData = {
        name: formData.name.trim(),
        description: formData.description.trim(),
        eu_responsible: euResponsible,
        logo: logoFile ? await fileToBase64(logoFile) : (logoUrl && logoUrl.startsWith('http') ? logoUrl : null),
        images: await Promise.all(imageFiles.map(file => fileToBase64(file))),
        existing_images: existingImages,
        images_to_delete: imagesToDelete,
      }

      if (editingBrand) {
        brandData.is_verified = isVerified
        await updateBrand(editingBrand.id, brandData)
      } else {
        await createBrand(brandData)
      }
      
      setShowModal(false)
    } catch (error) {
      console.error('Failed to save brand:', error)
    } finally {
      hideLoading()
    }
  }

  const allImageUrls = [...existingImages.map((url, idx) => ({ url, isExisting: true, index: idx })), 
                       ...imageUrls.slice(existingImages.length).map((url, idx) => ({ url, isExisting: false, index: existingImages.length + idx }))]

  const filteredBrands = brands.filter((brand) => {
    if (filterVerified !== 'all' && brand.is_verified !== filterVerified) return false
    const hasCompanyName = !!(brand.eu_responsible?.company_name && String(brand.eu_responsible.company_name).trim())
    if (filterEuCompany === 'has_name' && !hasCompanyName) return false
    if (filterEuCompany === 'no_name' && hasCompanyName) return false
    return true
  })

  useEffect(() => {
    setCurrentPage(1)
  }, [searchTerm, filterVerified, filterEuCompany])

  const totalPages = Math.ceil(filteredBrands.length / itemsPerPage)
  const startIndex = (currentPage - 1) * itemsPerPage
  const paginatedBrands = filteredBrands.slice(startIndex, startIndex + itemsPerPage)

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
              <i className="bi bi-tag me-2"></i>
              Brands
            </h2>
            <div className="d-flex gap-2">
              <Button variant="outline-secondary" onClick={() => setShowExportModal(true)}>
                <i className="bi bi-download me-1"></i>
                Export
              </Button>
              {canAdd && (
                <Button variant="primary" onClick={handleAdd}>
                  <i className="bi bi-plus me-1"></i>
                  Add Brand
                </Button>
              )}
            </div>
          </div>
        </Col>
      </Row>

      <Row className="mb-3 align-items-end">
        <Col md={4}>
          <Form.Group>
            <Form.Label className="small text-muted">Search</Form.Label>
            <Form.Control
              type="text"
              placeholder="Search brands..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </Form.Group>
        </Col>
        <Col md={3}>
          <Form.Group>
            <Form.Label className="small text-muted">Verified</Form.Label>
            <Form.Select
              value={filterVerified === 'all' ? 'all' : filterVerified ? 'verified' : 'not_verified'}
              onChange={(e) => {
                const v = e.target.value
                setFilterVerified(v === 'all' ? 'all' : v === 'verified')
              }}
            >
              <option value="all">All</option>
              <option value="verified">Verified only</option>
              <option value="not_verified">Not verified only</option>
            </Form.Select>
          </Form.Group>
        </Col>
        <Col md={3}>
          <Form.Group>
            <Form.Label className="small text-muted">EU responsible</Form.Label>
            <Form.Select
              value={filterEuCompany}
              onChange={(e) => setFilterEuCompany(e.target.value)}
            >
              <option value="all">All</option>
              <option value="has_name">Has company name</option>
              <option value="no_name">No company name</option>
            </Form.Select>
          </Form.Group>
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
                  <Table striped hover id="brands-table">
                    <thead>
                      <tr>
                        <th>#</th>
                        <th>Image</th>
                        <th>Name</th>
                        <th>Description</th>
                        <th className="text-center">Verified</th>
                        <th>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredBrands.length === 0 ? (
                        <tr>
                          <td colSpan="6" className="text-center py-4">
                            <p className="text-muted mb-0">No brands found</p>
                          </td>
                        </tr>
                      ) : (
                        paginatedBrands.map((brand, index) => (
                          <tr 
                            key={brand.id}
                            onClick={() => canEdit && handleEdit(brand)}
                            style={{ cursor: canEdit ? 'pointer' : 'default' }}
                          >
                            <td className="align-middle">{startIndex + index + 1}</td>
                            <td className="align-middle text-center">
                              {brand.logo_url ? (
                                <img 
                                  src={apiClient.addCacheBuster(brand.logo_url)} 
                                  alt={brand.name} 
                                  style={{ width: '50px', height: '50px', objectFit: 'contain', borderRadius: '4px' }} 
                                  onError={(e) => e.target.style.display = 'none'} 
                                />
                              ) : (
                                <div 
                                  className="product-image-placeholder d-flex align-items-center justify-content-center" 
                                  style={{ width: '50px', height: '50px', margin: '0 auto' }}
                                >
                                  <i className="bi bi-image"></i>
                                </div>
                              )}
                            </td>
                            <td className="align-middle">{brand.name}</td>
                            <td className="align-middle">{brand.description || 'N/A'}</td>
                            <td className="align-middle text-center">
                              {brand.is_verified ? (
                                <i className="bi bi-patch-check-fill text-success" title="Verified"></i>
                              ) : (
                                <span className="text-muted">—</span>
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
                                        handleEdit(brand)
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
                                        handleDelete(brand)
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
              {!loading && filteredBrands.length > itemsPerPage && (
                <div className="d-flex justify-content-between align-items-center mt-3 pt-3 border-top">
                  <small className="text-muted">
                    Showing {startIndex + 1}-{Math.min(startIndex + itemsPerPage, filteredBrands.length)} of {filteredBrands.length} brands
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
          <Modal.Title>{editingBrand ? 'Edit Brand' : 'Add Brand'}</Modal.Title>
        </Modal.Header>
        <Form onSubmit={handleSubmit}>
          <Modal.Body style={{ maxHeight: '70vh', overflowY: 'auto' }}>
            {/* Logo and Brand Name Section */}
            <Row className="mb-4">
              <Col md={3}>
                <div className="brand-logo-container">
                  <div className="brand-logo-display border rounded" style={{ 
                    width: '100%', 
                    height: '150px', 
                    borderRadius: '8px',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    position: 'relative',
                    overflow: 'hidden'
                  }}>
                    {logoUrl ? (
                      <>
                        <img 
                          src={logoUrl} 
                          alt="Brand Logo" 
                          style={{ 
                            maxWidth: '100%', 
                            maxHeight: '100%', 
                            objectFit: 'contain' 
                          }} 
                        />
                        <Button
                          variant="danger"
                          size="sm"
                          className="position-absolute top-0 end-0 m-1"
                          onClick={(e) => {
                            e.preventDefault()
                            handleRemoveLogo()
                          }}
                        >
                          <i className="bi bi-x"></i>
                        </Button>
                      </>
                    ) : (
                      <div className="text-center text-muted">
                        <i className="bi bi-image" style={{ fontSize: '3rem' }}></i>
                        <p className="mb-0">Logo</p>
                      </div>
                    )}
                  </div>
                  <input
                    type="file"
                    id="brand-logo-input"
                    accept="image/*"
                    className="d-none"
                    onChange={handleLogoChange}
                  />
                  <Button
                    variant="outline-primary"
                    size="sm"
                    className="mt-2 w-100"
                    onClick={(e) => {
                      e.preventDefault()
                      document.getElementById('brand-logo-input')?.click()
                    }}
                  >
                    <i className="bi bi-upload"></i> Upload Logo
                  </Button>
                </div>
              </Col>
              <Col md={9}>
                <Form.Group className="mb-3">
                  <Form.Label>Brand Name</Form.Label>
                  <div className="d-flex align-items-center gap-3 flex-wrap">
                    <Form.Control
                      type="text"
                      value={formData.name}
                      onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                      required
                      placeholder="Enter brand name"
                      className="form-control-lg flex-grow-1"
                      style={{ minWidth: '200px' }}
                    />
                    <div className="d-flex align-items-center gap-2 flex-shrink-0">
                      <Form.Check
                        type="switch"
                        id="brand-verified"
                        label={
                          <span style={{ fontSize: '1.2rem', fontWeight: 500 }}>Verified</span>
                        }
                        checked={isVerified}
                        onChange={(e) => setIsVerified(e.target.checked)}
                        disabled={!editingBrand || !canEdit}
                        className="mb-0 big-switch"
                      />
                      <style>{`
                        .big-switch .form-check-input[type="checkbox"] {
                          width: 3rem;
                          height: 1.7rem;
                        }
                        .big-switch .form-check-input:checked {
                          background-color: #0d6efd;
                        }
                        .big-switch .form-check-label {
                          font-size: 1.2rem;
                        }
                      `}</style>
                    </div>
                  </div>
                </Form.Group>
              </Col>
            </Row>

            {/* Description Section */}
            <Form.Group className="mb-4">
              <Form.Label>Description</Form.Label>
              <Form.Control
                as="textarea"
                rows={6}
                value={formData.description}
                onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                placeholder="Enter brand description..."
              />
            </Form.Group>

            {/* EU Responsible Company Information */}
            <h5 className="mb-3">
              <i className="bi bi-building me-2"></i>
              EU Responsible Company Information
            </h5>
            <Row>
              <Col md={6}>
                <Form.Group className="mb-3">
                  <Form.Label>Company Name</Form.Label>
                  <Form.Control
                    type="text"
                    name="company_name"
                    value={euResponsible.company_name}
                    onChange={handleEuResponsibleChange}
                    placeholder="Enter company name"
                  />
                </Form.Group>
              </Col>
              <Col md={3}>
                <Form.Group className="mb-3">
                  <Form.Label>Mobile</Form.Label>
                  <Form.Control
                    type="text"
                    name="mobile"
                    value={euResponsible.mobile}
                    onChange={handleEuResponsibleChange}
                    placeholder="Enter mobile number"
                  />
                </Form.Group>
              </Col>
              <Col md={3}>
                <Form.Group className="mb-3">
                  <Form.Label>Email</Form.Label>
                  <Form.Control
                    type="email"
                    name="email"
                    value={euResponsible.email}
                    onChange={handleEuResponsibleChange}
                    placeholder="Enter email address"
                  />
                </Form.Group>
              </Col>
            </Row>
            <Row>
              <Col md={6}>
                <Form.Group className="mb-3">
                  <Form.Label>Address Line 1</Form.Label>
                  <Form.Control
                    type="text"
                    name="address_address_line_1"
                    value={euResponsible.address?.address_line_1 || ''}
                    onChange={handleEuResponsibleChange}
                    placeholder="Enter address line 1"
                  />
                </Form.Group>
              </Col>
              <Col md={6}>
                <Form.Group className="mb-3">
                  <Form.Label>Address Line 2</Form.Label>
                  <Form.Control
                    type="text"
                    name="address_address_line_2"
                    value={euResponsible.address?.address_line_2 || ''}
                    onChange={handleEuResponsibleChange}
                    placeholder="Enter address line 2"
                  />
                </Form.Group>
              </Col>
            </Row>
            <Row>
              <Col md={4}>
                <Form.Group className="mb-3">
                  <Form.Label>Country/Region</Form.Label>
                  <div ref={countryDropdownRef} style={{ position: 'relative' }}>
                    <div className="input-group">
                      {euResponsible.address?.country_region && (
                        <span className="input-group-text" style={{ fontSize: '1.2rem' }}>
                          {getCountryFlag(euResponsible.address.country_region)}
                        </span>
                      )}
                      <Form.Control
                        type="text"
                        name="address_country_region"
                        value={
                          showCountryDropdown
                            ? countrySearchTerm
                            : euResponsible.address?.country_region || ''
                        }
                        onChange={(e) => {
                          setCountrySearchTerm(e.target.value)
                          if (!showCountryDropdown) {
                            setShowCountryDropdown(true)
                          }
                        }}
                        onFocus={() => {
                          setShowCountryDropdown(true)
                          setCountrySearchTerm('')
                        }}
                        placeholder="Search and select a country..."
                        autoComplete="off"
                      />
                      {euResponsible.address?.country_region && (
                        <Button
                          variant="outline-secondary"
                          onClick={() => {
                            setEuResponsible(prev => ({
                              ...prev,
                              address: {
                                ...prev.address,
                                country_region: '',
                              },
                            }))
                            setCountrySearchTerm('')
                          }}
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
                          overflowY: 'auto',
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
                                setEuResponsible(prev => ({
                                  ...prev,
                                  address: {
                                    ...prev.address,
                                    country_region: country,
                                  },
                                }))
                                setShowCountryDropdown(false)
                                setCountrySearchTerm('')
                              }}
                              onMouseEnter={(e) => e.currentTarget.classList.add('bg-secondary', 'bg-opacity-25')}
                              onMouseLeave={(e) => e.currentTarget.classList.remove('bg-secondary', 'bg-opacity-25')}
                            >
                              <span className="me-2" style={{ fontSize: '1.2rem' }}>
                                {getCountryFlag(country)}
                              </span>
                              <span>{country}</span>
                            </div>
                          ))
                        )}
                      </div>
                    )}
                  </div>
                </Form.Group>
              </Col>
              <Col md={4}>
                <Form.Group className="mb-3">
                  <Form.Label>State/City/Town</Form.Label>
                  <Form.Control
                    type="text"
                    name="address_state_city_town"
                    value={euResponsible.address?.state_city_town || ''}
                    onChange={handleEuResponsibleChange}
                    placeholder="Enter state/city/town"
                  />
                </Form.Group>
              </Col>
              <Col md={4}>
                <Form.Group className="mb-4">
                  <Form.Label>Zip Code</Form.Label>
                  <Form.Control
                    type="text"
                    name="address_zip_code"
                    value={euResponsible.address?.zip_code || ''}
                    onChange={handleEuResponsibleChange}
                    placeholder="Enter zip code"
                  />
                </Form.Group>
              </Col>
            </Row>

            {/* Images Gallery Section */}
            <div className="mb-4">
              <div className="d-flex justify-content-between align-items-center mb-3">
                <h5 className="mb-0">Images</h5>
                <input
                  type="file"
                  id="brand-images-input"
                  accept="image/*"
                  multiple
                  className="d-none"
                  onChange={handleImagesChange}
                />
                <Button
                  variant="outline-primary"
                  onClick={(e) => {
                    e.preventDefault()
                    document.getElementById('brand-images-input')?.click()
                  }}
                >
                  <i className="bi bi-plus"></i> Add Image
                </Button>
              </div>
              <div className="brand-images-gallery border rounded" style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))',
                gap: '1rem',
                minHeight: '150px',
                padding: '1rem',
                borderRadius: '8px'
              }}>
                {allImageUrls.length === 0 ? (
                  <div className="text-center text-muted w-100" style={{ gridColumn: '1 / -1' }}>
                    <i className="bi bi-images" style={{ fontSize: '3rem' }}></i>
                    <p className="mb-0">No images added yet</p>
                  </div>
                ) : (
                  allImageUrls.map((img, index) => (
                    <div
                      key={index}
                      className="border rounded"
                      style={{
                        position: 'relative',
                        width: '100%',
                        paddingTop: '100%',
                        borderRadius: '4px',
                        overflow: 'hidden'
                      }}
                    >
                      <img
                        src={img.url}
                        alt={`Brand image ${index + 1}`}
                        style={{
                          position: 'absolute',
                          top: 0,
                          left: 0,
                          width: '100%',
                          height: '100%',
                          objectFit: 'cover'
                        }}
                      />
                      <Button
                        variant="danger"
                        size="sm"
                        className="position-absolute top-0 end-0 m-1"
                        onClick={(e) => {
                          e.preventDefault()
                          handleRemoveImage(img.index, img.isExisting)
                        }}
                      >
                        <i className="bi bi-x"></i>
                      </Button>
                    </div>
                  ))
                )}
              </div>
            </div>
          </Modal.Body>
          <Modal.Footer>
            <Button variant="secondary" onClick={() => setShowModal(false)}>
              Cancel
            </Button>
            <Button variant="primary" type="submit">
              {editingBrand ? 'Update' : 'Create'} Brand
            </Button>
          </Modal.Footer>
        </Form>
      </Modal>

      <ExportBrandsModal show={showExportModal} onHide={() => setShowExportModal(false)} />
    </Container>
  )
}

export default Brands
