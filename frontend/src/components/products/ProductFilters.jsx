import React, { useState, useEffect, useCallback, useRef } from 'react'
import { Card, Row, Col, Form, Button, Badge } from 'react-bootstrap'
import { debounce } from '../../utils/helpers'
import apiClient from '../../services/api'

function ProductFilters({ filters, onFiltersChange, onClearFilters }) {
  const [search, setSearch] = useState(filters.search || '')
  const [category, setCategory] = useState(filters.categorie || '')
  const [brand, setBrand] = useState(filters.brand || '')
  const [dangerous, setDangerous] = useState(
    filters.is_dangerous === false ? 'false' : (filters.is_dangerous === true ? 'true' : '')
  )
  const [dropshipping, setDropshipping] = useState(
    filters.is_dropshipping === false ? 'false' : (filters.is_dropshipping === true ? 'true' : '')
  )
  const [clearance, setClearance] = useState(
    filters.is_clearance === false ? 'false' : (filters.is_clearance === true ? 'true' : '')
  )
  const [stock, setStock] = useState(filters.stock_filter || '')
  const [categories, setCategories] = useState([])
  const [brands, setBrands] = useState([])
  const [brandSearchTerm, setBrandSearchTerm] = useState('')
  const [showBrandDropdown, setShowBrandDropdown] = useState(false)
  const brandDropdownRef = useRef(null)
  const [channels, setChannels] = useState([])
  const [channelFilters, setChannelFilters] = useState({}) // { channelName: 'neutral' | 'included' | 'excluded' }
  const [channelsExpanded, setChannelsExpanded] = useState(false)
  const [completedProductsFilters, setCompletedProductsFilters] = useState({
    logistics_completed: 'neutral',
    seo_completed: 'neutral',
    others_completed: 'neutral',
  }) // { fieldName: 'neutral' | 'positive' | 'negative' }
  const [completedProductsExpanded, setCompletedProductsExpanded] = useState(false)

  useEffect(() => {
    // Load each filter data independently so they complete separately
    apiClient.getCategories()
      .then(categoriesData => {
        if (categoriesData?.categories) {
          // Handle both array of strings and array of objects
          const categoryList = categoriesData.categories
            .map(cat => {
              if (typeof cat === 'string') {
                return cat
              } else if (cat?.category_path) {
                return cat.category_path
              } else if (cat?.name) {
                return cat.name
              }
              return String(cat)
            })
            .filter(Boolean)

          setCategories([...new Set(categoryList)])
        }
      })
      .catch(error => {
        console.error('Failed to load categories:', error)
        setCategories([])
      })

    apiClient.getBrands({ limit: 1000 })
      .then(brandsData => {
        if (brandsData?.brands) {
          const sortedBrands = [...brandsData.brands].sort((a, b) =>
            (a.name || '').localeCompare(b.name || '')
          )
          setBrands(sortedBrands)
        }
      })
      .catch(error => {
        console.error('Failed to load brands:', error)
        setBrands([])
      })

    apiClient.getChannels({ limit: 10000 })
      .then(channelsData => {
        if (channelsData?.channels) {
          setChannels(channelsData.channels)
          const initialChannelFilters = {}
          channelsData.channels.forEach(channel => {
            initialChannelFilters[channel.name] = 'neutral'
          })
          setChannelFilters(initialChannelFilters)
        }
      })
      .catch(error => {
        console.error('Failed to load channels:', error)
        setChannels([])
      })
  }, [])

  useEffect(() => {
    const handleClickOutside = (event) => {
      if (brandDropdownRef.current && !brandDropdownRef.current.contains(event.target)) {
        setShowBrandDropdown(false)
      }
    }
    if (showBrandDropdown) {
      document.addEventListener('mousedown', handleClickOutside)
    }
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [showBrandDropdown])

  const onFiltersChangeRef = useRef(onFiltersChange)
  useEffect(() => {
    onFiltersChangeRef.current = onFiltersChange
  }, [onFiltersChange])

  // Create stable debounced search function using useRef
  // This ensures the debounced function is only created once and persists across renders
  // It will always use the latest onFiltersChange via the ref
  const debouncedSearchRef = useRef(
    debounce((value) => {
      onFiltersChangeRef.current({ search: value || null })
    }, 800)
  )

  const handleSearchChange = (e) => {
    const value = e.target.value
    setSearch(value)
    debouncedSearchRef.current(value)
  }

  const handleCategoryChange = (e) => {
    const value = e.target.value
    setCategory(value)
    onFiltersChange({ categorie: value || null })
  }

  const handleBrandSelect = (value) => {
    setBrand(value)
    setBrandSearchTerm('')
    setShowBrandDropdown(false)
    onFiltersChange({ brand: value || null })
  }

  const brandDisplayLabel = brand === '__missing__' ? 'Missing Brand' : (brand || 'All Brands')
  const filteredBrands = brands.filter(b =>
    b.name?.toLowerCase().includes(brandSearchTerm.toLowerCase())
  )

  const handleDangerousChange = (e) => {
    const value = e.target.value
    setDangerous(value)
    onFiltersChange({ is_dangerous: value === '' ? null : value === 'true' })
  }

  const handleDropshippingChange = (e) => {
    const value = e.target.value
    setDropshipping(value)
    onFiltersChange({ is_dropshipping: value === '' ? null : value === 'true' })
  }

  const handleClearanceChange = (e) => {
    const value = e.target.value
    setClearance(value)
    onFiltersChange({ is_clearance: value === '' ? null : value === 'true' })
  }

  const handleStockChange = (e) => {
    const value = e.target.value
    setStock(value)
    onFiltersChange({ stock_filter: value || null })
  }

  const updateChannelFilter = useCallback((newChannelFilters) => {
    const channelFilterObj = {}
    Object.keys(newChannelFilters).forEach(channelName => {
      const state = newChannelFilters[channelName]
      if (state !== 'neutral') {
        channelFilterObj[channelName] = state === 'included'
      }
    })
    
    if (Object.keys(channelFilterObj).length > 0) {
      onFiltersChange({ channel_filter: JSON.stringify(channelFilterObj) })
    } else {
      // Remove channel_filter from filters instead of setting to undefined
      onFiltersChange({ channel_filter: null })
    }
  }, [onFiltersChange])

  const toggleChannelFilter = (channelName) => {
    setChannelFilters(prev => {
      const currentState = prev[channelName] || 'neutral'
      let newState = 'neutral'
      
      // Cycle: neutral -> included -> excluded -> neutral
      if (currentState === 'neutral') {
        newState = 'included'
      } else if (currentState === 'included') {
        newState = 'excluded'
      } else {
        newState = 'neutral'
      }
      
      const updated = {
        ...prev,
        [channelName]: newState
      }

      updateChannelFilter(updated)
      
      return updated
    })
  }

  const selectAllChannels = (state) => {
    setChannelFilters(prev => {
      const newFilters = { ...prev }
      channels.forEach(channel => {
        newFilters[channel.name] = state
      })
      updateChannelFilter(newFilters)
      return newFilters
    })
  }

  const clearAllChannels = () => {
    setChannelFilters(prev => {
      const newFilters = { ...prev }
      channels.forEach(channel => {
        newFilters[channel.name] = 'neutral'
      })
      updateChannelFilter(newFilters)
      return newFilters
    })
  }

  const updateCompletedProductsFilter = useCallback((newFilters) => {
    const completedProductsObj = {}
    Object.keys(newFilters).forEach(fieldName => {
      const state = newFilters[fieldName]
      if (state !== 'neutral') {
        // positive = true (completed), negative = false (not completed)
        completedProductsObj[fieldName] = state === 'positive'
      }
    })
    
    if (Object.keys(completedProductsObj).length > 0) {
      // Send as JSON string - like channel_filter
      onFiltersChange({ completed_products: JSON.stringify(completedProductsObj) })
    } else {
      onFiltersChange({ completed_products: null })
    }
  }, [onFiltersChange])

  const toggleCompletedProductsFilter = (fieldName) => {
    setCompletedProductsFilters(prev => {
      const currentState = prev[fieldName] || 'neutral'
      let newState = 'neutral'
      
      // Cycle: neutral -> positive -> negative -> neutral
      if (currentState === 'neutral') {
        newState = 'positive'
      } else if (currentState === 'positive') {
        newState = 'negative'
      } else {
        newState = 'neutral'
      }
      
      const updated = {
        ...prev,
        [fieldName]: newState
      }

      updateCompletedProductsFilter(updated)
      
      return updated
    })
  }

  const clearAllCompletedProducts = () => {
    setCompletedProductsFilters(prev => {
      const newFilters = {
        logistics_completed: 'neutral',
        seo_completed: 'neutral',
        others_completed: 'neutral',
      }
      updateCompletedProductsFilter(newFilters)
      return newFilters
    })
  }

  const handleClearFilters = () => {
    setSearch('')
    setCategory('')
    setBrand('')
    setDangerous('')
    setDropshipping('')
    setClearance('')
    setStock('')
    const resetChannelFilters = {}
    channels.forEach(channel => {
      resetChannelFilters[channel.name] = 'neutral'
    })
    setChannelFilters(resetChannelFilters)
    updateChannelFilter(resetChannelFilters)
    const resetCompletedProductsFilters = {
      logistics_completed: 'neutral',
      seo_completed: 'neutral',
      others_completed: 'neutral',
    }
    setCompletedProductsFilters(resetCompletedProductsFilters)
    updateCompletedProductsFilter(resetCompletedProductsFilters)
    onClearFilters()
  }

  return (
    <Card className="mb-3">
      <Card.Body>
        <div className="filter-section">
          <div className="filter-section-title">Basic Filters</div>
          <Row className="filter-row">
            <Col lg={2} md={4}>
              <Form.Group>
                <Form.Label>Search</Form.Label>
                <Form.Control
                  type="text"
                  placeholder="Search by SKU, title, brand..."
                  value={search}
                  onChange={handleSearchChange}
                />
              </Form.Group>
            </Col>
            <Col lg={2} md={4}>
              <Form.Group>
                <Form.Label>Category</Form.Label>
                <Form.Select value={category} onChange={handleCategoryChange}>
                  <option value="">All Categories</option>
                  <option value="__missing__">Missing Category</option>
                  {categories.map((cat, index) => {
                    const catValue = typeof cat === 'string' ? cat : (cat?.category_path || cat?.name || String(cat))
                    const catKey = typeof cat === 'string' ? cat : (cat?.category_id || cat?.id || index)
                    return (
                      <option key={catKey} value={catValue}>
                        {catValue}
                      </option>
                    )
                  })}
                </Form.Select>
              </Form.Group>
            </Col>
            <Col lg={2} md={4}>
              <Form.Group>
                <Form.Label>Brand</Form.Label>
                <div ref={brandDropdownRef} className="brand-autocomplete-wrapper">
                  <div
                    className="form-select brand-select-trigger"
                    onClick={() => {
                      setBrandSearchTerm('')
                      setShowBrandDropdown(prev => !prev)
                    }}
                  >
                    {brandDisplayLabel}
                  </div>
                  {showBrandDropdown && (
                    <div className="brand-dropdown-list">
                      <div className="brand-search-container">
                        <div className="brand-search-input-wrapper">
                          <i className="bi bi-search brand-search-icon"></i>
                          <Form.Control
                            type="text"
                            placeholder="Search brands..."
                            value={brandSearchTerm}
                            onChange={(e) => setBrandSearchTerm(e.target.value)}
                            autoComplete="off"
                            className="brand-search-input"
                            autoFocus
                          />
                        </div>
                      </div>
                      <div
                        className={`brand-dropdown-item none-option${brand === '' ? ' active' : ''}`}
                        onClick={() => handleBrandSelect('')}
                      >
                        All Brands
                      </div>
                      <div
                        className={`brand-dropdown-item none-option${brand === '__missing__' ? ' active' : ''}`}
                        onClick={() => handleBrandSelect('__missing__')}
                      >
                        Missing Brand
                      </div>
                      {filteredBrands.map((b) => (
                        <div
                          key={b.id}
                          className={`brand-dropdown-item${brand === b.name ? ' active' : ''}`}
                          onClick={() => handleBrandSelect(b.name)}
                        >
                          {b.name}
                        </div>
                      ))}
                      {filteredBrands.length === 0 && (
                        <div className="brand-dropdown-item no-results">No brands found</div>
                      )}
                    </div>
                  )}
                </div>
              </Form.Group>
            </Col>
            <Col lg={2} md={4}>
              <Form.Group>
                <Form.Label>Safety</Form.Label>
                <Form.Select value={dangerous} onChange={handleDangerousChange}>
                  <option value="">All Products</option>
                  <option value="false">Safe</option>
                  <option value="true">Dangerous</option>
                </Form.Select>
              </Form.Group>
            </Col>
            <Col lg={2} md={4}>
              <Form.Group>
                <Form.Label>Dropshipping</Form.Label>
                <Form.Select value={dropshipping} onChange={handleDropshippingChange}>
                  <option value="">All Products</option>
                  <option value="false">Not Dropshipping</option>
                  <option value="true">Dropshipping</option>
                </Form.Select>
              </Form.Group>
            </Col>
            <Col lg={2} md={4}>
              <Form.Group>
                <Form.Label>Clearance</Form.Label>
                <Form.Select value={clearance} onChange={handleClearanceChange}>
                  <option value="">All Products</option>
                  <option value="false">Not Clearance</option>
                  <option value="true">Clearance</option>
                </Form.Select>
              </Form.Group>
            </Col>
            <Col lg={2} md={4}>
              <Form.Group>
                <Form.Label>Stock Level</Form.Label>
                <Form.Select value={stock} onChange={handleStockChange}>
                  <option value="">All Stock Levels</option>
                  <option value="in_stock">In Stock (&gt;10)</option>
                  <option value="low_stock">Low Stock (1-10)</option>
                  <option value="out_of_stock">Out of Stock (0)</option>
                </Form.Select>
              </Form.Group>
            </Col>
          </Row>
        </div>

        <div className="filter-section mt-3">
          <div className="filter-section-title">Sales Channels</div>
          <Row className="filter-row">
            <Col xs={12}>
              <Form.Group>
                <Form.Label>
                  <i className="bi bi-shop me-1"></i>
                  Sales Channel
                </Form.Label>
                <div className="sales-channel-wrapper">
                  {!channelsExpanded && (
                    <div className="mb-2">
                      {channels.length === 0 ? (
                        <div className="text-center py-2">
                          <div className="spinner-border spinner-border-sm" role="status">
                            <span className="visually-hidden">Loading channels...</span>
                          </div>
                          <p className="text-muted mt-2 small mb-0">Loading channels...</p>
                        </div>
                      ) : (
                        <Button
                          type="button"
                          variant="outline-secondary"
                          size="sm"
                          onClick={() => setChannelsExpanded(true)}
                        >
                          <i className="bi bi-chevron-down me-1"></i>
                          Expand Sales Channels
                          <Badge bg="secondary" className="ms-2">{channels.length}</Badge>
                        </Button>
                      )}
                    </div>
                  )}
                  {channelsExpanded && (
                    <>
                      <div className="d-flex justify-content-between align-items-center mb-2">
                        <Button
                          type="button"
                          variant="outline-secondary"
                          size="sm"
                          onClick={() => setChannelsExpanded(false)}
                        >
                          <i className="bi bi-chevron-up me-1"></i>
                          Collapse Sales Channels
                        </Button>
                        <span className="text-muted small">
                          {channels.length} channel{channels.length !== 1 ? 's' : ''} available
                        </span>
                      </div>
                      <div className="sales-channel-toggles">
                        {channels.length === 0 ? (
                          <div className="text-center py-3">
                            <div className="spinner-border spinner-border-sm" role="status">
                              <span className="visually-hidden">Loading channels...</span>
                            </div>
                            <p className="text-muted mt-2 small">Loading channels...</p>
                          </div>
                        ) : (
                          <div className="d-flex flex-wrap gap-2">
                            {channels.map(channel => {
                              const state = channelFilters[channel.name] || 'neutral'
                              let btnVariant = 'outline-secondary'
                              let icon = 'bi-plus'
                              
                              if (state === 'included') {
                                btnVariant = 'success'
                                icon = 'bi-check'
                              } else if (state === 'excluded') {
                                btnVariant = 'danger'
                                icon = 'bi-x'
                              }
                              
                              return (
                                <div key={channel.id} className="sales-channel-item">
                                  <span className="channel-label">{channel.name}</span>
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant={state === 'neutral' ? 'outline-secondary' : btnVariant}
                                    className="sales-channel-toggle"
                                    onClick={() => toggleChannelFilter(channel.name)}
                                    data-state={state}
                                  >
                                    <i className={`bi ${icon}`}></i>
                                  </Button>
                                </div>
                              )
                            })}
                          </div>
                        )}
                      </div>
                      {channels.length > 0 && (
                        <div className="sales-channel-controls mt-2">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline-secondary"
                            onClick={() => selectAllChannels('included')}
                          >
                            <i className="bi bi-check-all me-1"></i>
                            All Included
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline-secondary"
                            onClick={() => selectAllChannels('excluded')}
                            className="ms-2"
                          >
                            <i className="bi bi-x me-1"></i>
                            All Excluded
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline-secondary"
                            onClick={clearAllChannels}
                            className="ms-2"
                          >
                            <i className="bi bi-dash me-1"></i>
                            Clear All
                          </Button>
                        </div>
                      )}
                      <Form.Text className="d-block mt-2">
                        <i className="bi bi-info-circle me-1"></i>
                        Click <i className="bi bi-plus"></i> to include, <i className="bi bi-x"></i> to exclude, or <i className="bi bi-dash"></i> to not filter by channel
                      </Form.Text>
                    </>
                  )}
                </div>
              </Form.Group>
            </Col>
          </Row>
        </div>

        <div className="filter-section mt-3">
          <div className="filter-section-title">Completed Products</div>
          <Row className="filter-row">
            <Col xs={12}>
              <Form.Group>
                <Form.Label>
                  <i className="bi bi-check-circle me-1"></i>
                  Product Completion Status
                </Form.Label>
                <div className="sales-channel-wrapper">
                  {!completedProductsExpanded && (
                    <div className="mb-2">
                      <Button
                        type="button"
                        variant="outline-secondary"
                        size="sm"
                        onClick={() => setCompletedProductsExpanded(true)}
                      >
                        <i className="bi bi-chevron-down me-1"></i>
                        Expand Completion Filters
                        <Badge bg="secondary" className="ms-2">3</Badge>
                      </Button>
                    </div>
                  )}
                  {completedProductsExpanded && (
                    <>
                      <div className="d-flex justify-content-between align-items-center mb-2">
                        <Button
                          type="button"
                          variant="outline-secondary"
                          size="sm"
                          onClick={() => setCompletedProductsExpanded(false)}
                        >
                          <i className="bi bi-chevron-up me-1"></i>
                          Collapse Completion Filters
                        </Button>
                        <span className="text-muted small">
                          3 completion fields available
                        </span>
                      </div>
                      <div className="sales-channel-toggles">
                        <div className="d-flex flex-wrap gap-2">
                          {[
                            { key: 'logistics_completed', label: 'Logistics Completed' },
                            { key: 'seo_completed', label: 'SEO Completed' },
                            { key: 'others_completed', label: 'Others Completed' },
                          ].map(field => {
                            const state = completedProductsFilters[field.key] || 'neutral'
                            let btnVariant = 'outline-secondary'
                            let icon = 'bi-dash'
                            
                            if (state === 'positive') {
                              btnVariant = 'success'
                              icon = 'bi-check'
                            } else if (state === 'negative') {
                              btnVariant = 'danger'
                              icon = 'bi-x'
                            }
                            
                            return (
                              <div key={field.key} className="sales-channel-item">
                                <span className="channel-label">{field.label}</span>
                                <Button
                                  type="button"
                                  size="sm"
                                  variant={state === 'neutral' ? 'outline-secondary' : btnVariant}
                                  className="sales-channel-toggle"
                                  onClick={() => toggleCompletedProductsFilter(field.key)}
                                  data-state={state}
                                >
                                  <i className={`bi ${icon}`}></i>
                                </Button>
                              </div>
                            )
                          })}
                        </div>
                      </div>
                      <div className="sales-channel-controls mt-2">
                        <Button
                          type="button"
                          size="sm"
                          variant="outline-secondary"
                          onClick={() => {
                            setCompletedProductsFilters(prev => {
                              const newFilters = {
                                logistics_completed: 'positive',
                                seo_completed: 'positive',
                                others_completed: 'positive',
                              }
                              updateCompletedProductsFilter(newFilters)
                              return newFilters
                            })
                          }}
                        >
                          <i className="bi bi-check-all me-1"></i>
                          All Positive
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline-secondary"
                          onClick={() => {
                            setCompletedProductsFilters(prev => {
                              const newFilters = {
                                logistics_completed: 'negative',
                                seo_completed: 'negative',
                                others_completed: 'negative',
                              }
                              updateCompletedProductsFilter(newFilters)
                              return newFilters
                            })
                          }}
                          className="ms-2"
                        >
                          <i className="bi bi-x me-1"></i>
                          All Negative
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline-secondary"
                          onClick={clearAllCompletedProducts}
                          className="ms-2"
                        >
                          <i className="bi bi-dash me-1"></i>
                          Clear All
                        </Button>
                      </div>
                      <Form.Text className="d-block mt-2">
                        <i className="bi bi-info-circle me-1"></i>
                        Click <i className="bi bi-check"></i> for positive (completed), <i className="bi bi-x"></i> for negative (not completed), or <i className="bi bi-dash"></i> to not filter
                      </Form.Text>
                    </>
                  )}
                </div>
              </Form.Group>
            </Col>
          </Row>
        </div>

        <div className="mt-3 text-end">
          <Button variant="outline-secondary" size="sm" onClick={handleClearFilters}>
            <i className="bi bi-x-circle me-1"></i>
            Clear All Filters
          </Button>
        </div>
      </Card.Body>
    </Card>
  )
}

export default ProductFilters

