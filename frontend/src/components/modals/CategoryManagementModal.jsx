import React, { useEffect, useMemo, useState } from 'react'
import { Modal, Button, Form, Alert, Row, Col } from 'react-bootstrap'
import apiClient from '../../services/api'
import { useApp } from '../../contexts/AppContext'
import { useSettings } from '../../contexts/SettingsContext'

const buildTaxonomyTree = (options) => {
  const normalizedOptions = normalizeTaxonomyOptions(options)
  const root = new Map()

  normalizedOptions.forEach((option) => {
    const segments = option.browserPathSegments

    let currentLevel = root

    segments.forEach((segment, index) => {
      if (!currentLevel.has(segment)) {
        currentLevel.set(segment, {
          label: segment,
          pathSegments: segments.slice(0, index + 1),
          children: new Map(),
          option: null,
        })
      }

      const node = currentLevel.get(segment)
      if (index === segments.length - 1) {
        node.option = option
      }
      currentLevel = node.children
    })
  })

  return root
}

const normalizeTaxonomyOptions = (options) => {
  return options.map((option) => {
    const browserPathSegments = option.category_path
      .split(' > ')
      .map((segment) => segment.trim())
      .filter(Boolean)

    return {
      category_id: option.category_id,
      category_path: option.category_path,
      browser_path: browserPathSegments.join(' > '),
      browserPathSegments,
    }
  })
}

const mapLevelToItems = (levelMap) =>
  Array.from(levelMap.values())
    .sort((left, right) => left.label.localeCompare(right.label, undefined, { numeric: true }))
    .map((node) => ({
      label: node.label,
      pathSegments: node.pathSegments,
      hasChildren: node.children.size > 0,
      option: node.option,
      children: node.children,
    }))

const getNodeByPath = (tree, pathSegments) => {
  let currentLevel = tree
  let currentNode = null

  for (const segment of pathSegments) {
    currentNode = currentLevel.get(segment)
    if (!currentNode) {
      return null
    }
    currentLevel = currentNode.children
  }

  return currentNode
}

function CategoryManagementModal({ show, onHide, productSku, currentCategory, currentCategoryId, onCategoryChange }) {
  const { showToast } = useApp()
  const { settings, preferences } = useSettings()
  const [categoryId, setCategoryId] = useState('')
  const [categoryPath, setCategoryPath] = useState('')
  const [categorySearch, setCategorySearch] = useState('')
  const [browserPath, setBrowserPath] = useState([])
  const [taxonomyOptions, setTaxonomyOptions] = useState([])
  const [loadingTaxonomyOptions, setLoadingTaxonomyOptions] = useState(false)
  const [pendingBinding, setPendingBinding] = useState(null)
  const [manualPreview, setManualPreview] = useState(null)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [loadingAction, setLoadingAction] = useState(null) // 'bind', 'confirmBind', 'validate', 'confirmManual'
  const [vatRate, setVatRate] = useState(null)
  const [loadingVat, setLoadingVat] = useState(false)
  const [selectedCountry, setSelectedCountry] = useState('default')
  const [availableCountries, setAvailableCountries] = useState([])

  const taxonomyTree = useMemo(() => buildTaxonomyTree(taxonomyOptions), [taxonomyOptions])
  const searchValue = categorySearch.trim().toLowerCase()
  const filteredTaxonomyOptions = useMemo(
    () => {
      const uniqueOptions = new Map()

      taxonomyOptions.forEach((option) => {
        if (!searchValue) {
          return
        }

        const leafLabel = (option.browserPathSegments.at(-1) || option.category_path).toLowerCase()
        const matches =
          leafLabel.includes(searchValue) || option.category_id.toLowerCase().includes(searchValue)

        if (!matches) {
          return
        }

        const dedupeKey = option.browser_path.toLowerCase()
        if (!uniqueOptions.has(dedupeKey)) {
          uniqueOptions.set(dedupeKey, option)
        }
      })

      return Array.from(uniqueOptions.values())
    },
    [taxonomyOptions, searchValue, taxonomyTree]
  )

  const currentBrowserItems = useMemo(() => {
    if (searchValue) {
      return filteredTaxonomyOptions.map((option) => ({
        label: option.browserPathSegments.at(-1) || option.category_path,
        pathSegments: option.browserPathSegments,
        hasChildren: (getNodeByPath(taxonomyTree, option.browserPathSegments)?.children?.size || 0) > 0,
        option,
      }))
    }

    let currentLevel = taxonomyTree
    for (const segment of browserPath) {
      const nextNode = currentLevel.get(segment)
      if (!nextNode) {
        return []
      }
      currentLevel = nextNode.children
    }

    return mapLevelToItems(currentLevel)
  }, [browserPath, filteredTaxonomyOptions, searchValue, taxonomyTree])

  const currentCountry = settings?.general?.language || preferences?.language || 'en'

  const loadCountries = async () => {
    try {
      const response = await apiClient.getSupportedLanguages()
      if (response?.languages) {
        setAvailableCountries(response.languages)
      }
    } catch (error) {
      console.error('Failed to load countries:', error)
    }
  }

  const loadTaxonomyOptions = async () => {
    try {
      setLoadingTaxonomyOptions(true)
      const response = await apiClient.getProductTaxonomyOptions()
      setTaxonomyOptions(normalizeTaxonomyOptions(response?.categories || []))
    } catch (error) {
      console.error('Failed to load product taxonomy options:', error)
      showToast(error.message || 'Failed to load Shopify categories', 'error')
    } finally {
      setLoadingTaxonomyOptions(false)
    }
  }

  const fetchVatRate = async (catId, country) => {
    const countryToUse = country || selectedCountry || currentCountry
    if (!catId || !countryToUse) {
      setVatRate(null)
      return
    }
    try {
      setLoadingVat(true)
      // Send 'EN' when 'default' is selected, otherwise uppercase the country code
      const countryParam = countryToUse === 'default' ? 'EN' : countryToUse.toUpperCase()
      const rate = await apiClient.getVatRate(catId, countryParam)
      setVatRate(rate)
    } catch (error) {
      console.error('Failed to fetch VAT rate:', error)
      setVatRate(null)
    } finally {
      setLoadingVat(false)
    }
  }

  const handleCountryChange = (newCountry) => {
    setSelectedCountry(newCountry)
    if (categoryId) {
      fetchVatRate(categoryId, newCountry)
    }
  }

  useEffect(() => {
    if (show) {
      loadCountries()
      loadTaxonomyOptions()
      
      // Initialize selected country from current language setting
      // If current language is 'en', use 'default', otherwise use uppercase country code
      const initialCountry = currentCountry.toLowerCase() === 'en' ? 'default' : currentCountry.toUpperCase()
      setSelectedCountry(initialCountry)
      
      if (currentCategoryId) {
        setCategoryId(String(currentCategoryId))
        fetchVatRate(currentCategoryId, initialCountry)
      } else {
        setCategoryId('')
        setVatRate(null)
      }
      if (currentCategory) {
        setCategoryPath(currentCategory)
        setCategorySearch('')
      } else {
        setCategoryPath('')
        setCategorySearch('')
      }
      setBrowserPath([])
      setPendingBinding(null)
      setManualPreview(null)
      setError('')
      setSuccess('')
    }
  }, [show, currentCategoryId, currentCategory, currentCountry])

  const handleBindCategory = async () => {
    if (!productSku) {
      setError('No product selected')
      return
    }

    try {
      setLoadingAction('bind')
      setError('')
      
      const response = await apiClient.bindProductCategory(productSku)
      
      if (response.category_id && response.category_path) {
        setPendingBinding({
          category_id: response.category_id,
          category_path: response.category_path
        })
        // Don't update categoryId/categoryPath here - wait for confirmation
      } else {
        setError('No matching category found')
      }
    } catch (error) {
      console.error('Failed to bind category:', error)
      setError(error.message || 'Failed to bind category')
    } finally {
      setLoadingAction(null)
    }
  }

  const handleConfirmBindCategory = async () => {
    if (!productSku || !pendingBinding) {
      setError('Missing product or category information')
      return
    }

    try {
      setLoadingAction('confirmBind')
      
      const response = await apiClient.updateProductCategoryManual(productSku, pendingBinding.category_id)
      
      if (response.category_id && response.category_path) {
        setCategoryId(String(response.category_id))
        setCategoryPath(response.category_path)
        setPendingBinding(null)
        onCategoryChange(response)
        // Clear cache to ensure fresh data on next load
        apiClient.clearCache()
        setSuccess(`Category bound successfully: ${response.category_path}`)
        setTimeout(() => setSuccess(''), 3000)
        fetchVatRate(response.category_id, selectedCountry)
      } else {
        setError('Failed to update category')
      }
    } catch (error) {
      console.error('Failed to update category:', error)
      setError(error.message || 'Failed to update category')
    } finally {
      setLoadingAction(null)
    }
  }

  const handleValidateCategory = async () => {
    const catId = categoryId.trim()
    if (!catId) {
      setError('Please select a Shopify category')
      return
    }

    try {
      setLoadingAction('validate')
      
      const response = await apiClient.validateCategoryId(catId)
      
      if (response.valid && response.category_path) {
        setManualPreview({
          category_id: catId,
          category_path: response.category_path
        })
        setError('')
      } else {
        setError('Invalid category ID')
        setManualPreview(null)
      }
    } catch (error) {
      console.error('Failed to validate category:', error)
      setError(error.message || 'Failed to validate category ID')
      setManualPreview(null)
    } finally {
      setLoadingAction(null)
    }
  }

  const handleConfirmManualCategory = async () => {
    const catId = categoryId.trim()
    if (!productSku || !catId) {
      setError('Missing product or category information')
      return
    }

    try {
      setLoadingAction('confirmManual')
      
      const response = await apiClient.updateProductCategoryManual(productSku, catId)
      
      if (response.category_id && response.category_path) {
        setCategoryId(String(response.category_id))
        setCategoryPath(response.category_path)
        setManualPreview(null)
        onCategoryChange(response)
        // Clear cache to ensure fresh data on next load
        apiClient.clearCache()
        setSuccess(`Category updated successfully: ${response.category_path}`)
        setTimeout(() => setSuccess(''), 3000)
        fetchVatRate(response.category_id, selectedCountry)
      } else {
        setError('Failed to update category')
      }
    } catch (error) {
      console.error('Failed to update category:', error)
      setError(error.message || 'Failed to update category')
    } finally {
      setLoadingAction(null)
    }
  }

  const handleCategorySelection = (selectedId) => {
    const selectedOption = taxonomyOptions.find((option) => option.category_id === selectedId)
    setCategoryId(selectedId)
    setCategoryPath(selectedOption?.category_path || '')
    setCategorySearch('')
    setManualPreview(null)
    setError('')
  }

  const handleBrowserBack = () => {
    setBrowserPath((currentPath) => currentPath.slice(0, -1))
  }

  const handleBrowserJump = (index) => {
    setBrowserPath((currentPath) => currentPath.slice(0, index + 1))
  }

  const handleBrowserExpand = (item) => {
    if (!item.hasChildren) {
      return
    }
    setBrowserPath(item.pathSegments)
    setCategorySearch('')
  }

  const handleBrowserSelect = (item) => {
    if (searchValue) {
      if (item.option) {
        handleCategorySelection(item.option.category_id)
        if (item.hasChildren) {
          handleBrowserExpand(item)
        }
        return
      }
      if (item.pathSegments.length > 0) {
        handleBrowserExpand(item)
      }
      return
    }

    if (item.hasChildren) {
      if (item.option) {
        handleCategorySelection(item.option.category_id)
        handleBrowserExpand(item)
      } else {
        handleBrowserExpand(item)
      }
      return
    }

    if (item.option) {
      handleCategorySelection(item.option.category_id)
    }
  }

  return (
    <Modal show={show} onHide={onHide} size="lg">
      <Modal.Header closeButton>
        <Modal.Title>Manage Product Category</Modal.Title>
      </Modal.Header>
      <Modal.Body>
        <div className="mb-4">
          <h6 className="mb-3">
            <i className="bi bi-magic"></i> Automatic Category Binding
          </h6>
          <Button type="button" variant="primary" className="w-100" onClick={handleBindCategory} disabled={loadingAction !== null}>
            {loadingAction === 'bind' ? (
              <><span className="spinner-border spinner-border-sm me-2" role="status"></span>Searching...</>
            ) : (
              <><i className="bi bi-search me-1"></i>Bind Category</>
            )}
          </Button>
          {pendingBinding && (
            <Alert variant="info" className="mt-3">
              <div className="d-flex justify-content-between align-items-start">
                <div>
                  <strong>Found Shopify Category:</strong>
                  <div className="mt-1">{pendingBinding.category_path}</div>
                </div>
                <Button type="button" variant="success" size="sm" onClick={handleConfirmBindCategory} disabled={loadingAction !== null}>
                  {loadingAction === 'confirmBind' ? (
                    <><span className="spinner-border spinner-border-sm me-1" role="status"></span>Saving...</>
                  ) : (
                    <><i className="bi bi-check"></i> Confirm</>
                  )}
                </Button>
              </div>
            </Alert>
          )}
        </div>

        <hr />

        <div className="mb-4">
          <h6 className="mb-3">
            <i className="bi bi-folder"></i> Current Shopify Category
          </h6>
          <Row>
            <Col md={3}>
              <div className="border rounded p-3 bg-body-secondary text-center">
                <div className="text-muted small mb-1">Category ID</div>
                <div className="h5 mb-0 fw-bold">{categoryId || '-'}</div>
              </div>
            </Col>
            <Col md={9}>
              <div className="border rounded p-3 bg-body-secondary">
                <div className="text-muted small mb-1">Shopify Category</div>
                <div className="fw-medium">{categoryPath || currentCategory || 'No category assigned'}</div>
              </div>
            </Col>
          </Row>
        </div>

        <hr />

        <div className="mb-3">
          <h6 className="mb-3">
            <i className="bi bi-pencil"></i> Manual Shopify Category Update
          </h6>
          <div className="mb-3">
            <Form.Label>Shopify Category</Form.Label>
            <Form.Control
              type="text"
              value={categorySearch}
              onChange={(e) => setCategorySearch(e.target.value)}
              placeholder="Search Shopify categories..."
              className="mb-2"
            />
            <div className="border rounded overflow-hidden">
              <div className="bg-body-secondary border-bottom px-3 py-2 d-flex align-items-center gap-2">
                <Button
                  type="button"
                  variant="link"
                  className="p-0 text-decoration-none"
                  onClick={handleBrowserBack}
                  disabled={searchValue || browserPath.length === 0}
                >
                  <i className="bi bi-arrow-left fs-5"></i>
                </Button>
                <div className="flex-grow-1">
                  <div className="small text-muted">
                    {searchValue ? 'Search results' : browserPath.slice(0, -1).join(' > ')}
                  </div>
                  <div className="fw-medium">
                    {searchValue
                      ? 'Shopify Categories'
                      : (browserPath.at(-1) || 'Browse Shopify Categories')}
                  </div>
                </div>
              </div>
              <div style={{ maxHeight: '420px', overflowY: 'auto' }} className="p-3">
                {loadingTaxonomyOptions ? (
                  <div className="text-muted">Loading Shopify categories...</div>
                ) : searchValue ? (
                  currentBrowserItems.length === 0 ? (
                    <div className="text-muted">No Shopify categories found.</div>
                  ) : (
                    <>
                      <div className="small text-muted mb-2">Search results</div>
                      <div className="d-flex flex-column gap-2">
                        {currentBrowserItems.map((item, index) => {
                          const isSelected = item.option?.category_id === categoryId
                          return (
                            <div
                              key={`${item.pathSegments.join(' > ')}-${index}`}
                              className={`border rounded px-3 py-2 ${
                                isSelected ? 'border-primary bg-body-secondary' : ''
                              }`}
                            >
                              <div className="d-flex align-items-start justify-content-between gap-2">
                                <button
                                  type="button"
                                  className="btn btn-link text-start text-decoration-none text-reset p-0 flex-grow-1"
                                  onClick={() => handleBrowserSelect(item)}
                                >
                                  <div className="fw-medium">{item.label}</div>
                                  <div className="small text-muted">{item.pathSegments.join(' > ')}</div>
                                </button>
                                {item.hasChildren ? (
                                  <Button
                                    type="button"
                                    variant="link"
                                    className="p-0 text-decoration-none"
                                    onClick={() => handleBrowserExpand(item)}
                                  >
                                    <i className="bi bi-chevron-right"></i>
                                  </Button>
                                ) : null}
                              </div>
                            </div>
                          )
                        })}
                      </div>
                    </>
                  )
                ) : currentBrowserItems.length === 0 ? (
                  <div className="text-muted">No Shopify categories found.</div>
                ) : (
                  <div className="d-flex flex-column gap-1">
                    {currentBrowserItems.map((item, index) => {
                      const isSelected = item.option?.category_id === categoryId

                      return (
                        <div
                          key={`${item.pathSegments.join(' > ')}-${index}`}
                          className={`rounded px-3 py-3 d-flex align-items-center justify-content-between ${
                            isSelected ? 'bg-body-secondary' : 'bg-transparent'
                          }`}
                        >
                          <button
                            type="button"
                            className="btn btn-link text-start text-decoration-none text-reset p-0 flex-grow-1 me-3"
                            onClick={() => handleBrowserSelect(item)}
                          >
                            <div className="fw-medium">{item.label}</div>
                            {browserPath.length > 0 ? (
                              <div className="small text-muted">
                                {item.pathSegments.slice(0, -1).join(' > ')}
                              </div>
                            ) : null}
                          </button>
                          {item.hasChildren ? (
                            <Button
                              type="button"
                              variant="link"
                              className="p-0 text-decoration-none"
                              onClick={() => handleBrowserExpand(item)}
                            >
                              <i className="bi bi-chevron-right"></i>
                            </Button>
                          ) : isSelected ? (
                            <i className="bi bi-check-lg text-primary"></i>
                          ) : null}
                        </div>
                      )
                    })}
                  </div>
                )}
              </div>
              {!searchValue && browserPath.length > 0 ? (
                <div className="border-top px-3 py-2 small text-muted">
                  {browserPath.map((segment, index) => (
                    <React.Fragment key={`${segment}-${index}`}>
                      {index > 0 ? ' > ' : ''}
                      <button
                        type="button"
                        className="btn btn-link btn-sm p-0 align-baseline text-decoration-none"
                        onClick={() => handleBrowserJump(index)}
                      >
                        {segment}
                      </button>
                    </React.Fragment>
                  ))}
                </div>
              ) : null}
            </div>
            <div className="d-flex justify-content-end mt-2">
              <Button type="button" variant="outline-primary" onClick={handleValidateCategory} disabled={loadingAction !== null || !categoryId}>
                {loadingAction === 'validate' ? (
                  <><span className="spinner-border spinner-border-sm me-1" role="status"></span>Validating...</>
                ) : (
                  <><i className="bi bi-check-circle"></i> Validate</>
                )}
              </Button>
            </div>
          </div>
          {manualPreview && (
            <Alert variant="info">
              <div className="d-flex justify-content-between align-items-start">
                <div>
                  <strong>Shopify Category Preview:</strong>
                  <div className="mt-1">{manualPreview.category_path}</div>
                  <div className="text-muted small mt-1">Mapping ID: {manualPreview.category_id}</div>
                </div>
                <Button type="button" variant="success" size="sm" onClick={handleConfirmManualCategory} disabled={loadingAction !== null}>
                  {loadingAction === 'confirmManual' ? (
                    <><span className="spinner-border spinner-border-sm me-1" role="status"></span>Saving...</>
                  ) : (
                    <><i className="bi bi-check"></i> Confirm</>
                  )}
                </Button>
              </div>
            </Alert>
          )}
        </div>

        <hr />

        <div className="mb-3">
          <h6 className="mb-3">
            <i className="bi bi-percent"></i> VAT Rate
          </h6>
          <Row className="align-items-end">
            <Col md={6}>
              <Form.Group>
                <Form.Label className="text-muted small mb-1">Country</Form.Label>
                <Form.Select
                  value={selectedCountry}
                  onChange={(e) => handleCountryChange(e.target.value)}
                  disabled={loadingVat}
                >
                  <option value="default">default</option>
                  {availableCountries
                    .filter((code) => code.toLowerCase() !== 'en')
                    .map((code) => (
                      <option key={code} value={code.toUpperCase()}>
                        {code.toUpperCase()}
                      </option>
                    ))}
                </Form.Select>
              </Form.Group>
            </Col>
            <Col md={6}>
              <div className="border rounded p-3 bg-body-secondary text-center">
                <div className="text-muted small mb-1">VAT Rate</div>
                <div className="h5 mb-0 fw-bold">
                  {loadingVat ? (
                    <span className="spinner-border spinner-border-sm" role="status"></span>
                  ) : vatRate !== null ? (
                    `${vatRate}%`
                  ) : (
                    <span className="text-muted">-</span>
                  )}
                </div>
              </div>
            </Col>
          </Row>
          <Form.Text className="text-muted">
            VAT rate is determined by the product category and selected country
          </Form.Text>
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
      </Modal.Body>
      <Modal.Footer>
        <Button variant="secondary" onClick={onHide}>
          Close
        </Button>
      </Modal.Footer>
    </Modal>
  )
}

export default CategoryManagementModal

