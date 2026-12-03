import React, { useState, useEffect } from 'react'
import { Modal, Button, Form, Row, Col, Badge, Spinner, InputGroup, ListGroup, Nav, Tab } from 'react-bootstrap'
import { useApp } from '../../contexts/AppContext'
import apiClient from '../../services/api'
import * as XLSX from 'xlsx'
import { normalizeProductMetafieldsMap } from '../../utils/productMetafields'

const EXPORT_COLUMNS = {
  'sku': { label: 'SKU' },
  'title': { label: 'Title' },
  'title_MKTP_variants': { label: 'Marketplace Titles' },
  'brand': { label: 'Brand' },
  'categorie': { label: 'Category' },
  'category_id': { label: 'Category ID' },
  'pa': { label: 'Price' },
  'stock': { label: 'Stock' },
  'weight': { label: 'Weight' },
  'length': { label: 'Length' },
  'width': { label: 'Width' },
  'height': { label: 'Height' },
  'measurement': { label: 'Measurement' },
  'channels': { label: 'Sales Channels' },
  'is_dangerous': { label: 'Is Dangerous' },
  'is_dropshipping': { label: 'Is Dropshipping' },
  'is_clearance': { label: 'Is Clearance' },
  'picture_url': { label: 'Picture URL' },
  'real_img_link': { label: 'Real Image Links' },
  'ecommerce_images': { label: 'E-commerce Images' },
  'barcode': { label: 'Barcodes' },
  'batchcode': { label: 'Batch Code' },
  'metafields': { label: 'Metafields' },
  'desc_shopify': { label: 'Shopify Description' },
  'desc_html': { label: 'HTML Description' },
}

const DEFAULT_EXPORT_COLUMNS = [
  'sku', 'title', 'brand', 'categorie', 'pa',
  'stock', 'weight', 'channels', 'is_dangerous', 'is_dropshipping', 'is_clearance', 'barcode'
]

function ExportProductsModal({ show, onHide }) {
  const { showToast } = useApp()
  const [selectedColumns, setSelectedColumns] = useState([...DEFAULT_EXPORT_COLUMNS])
  const [exportFormat, setExportFormat] = useState('excel')
  const [exportMode, setExportMode] = useState('all') // 'all', 'selected', or 'by_channel'
  const [skuInput, setSkuInput] = useState('')
  const [selectedSkus, setSelectedSkus] = useState([])
  const [loading, setLoading] = useState(false)
  const [searchResults, setSearchResults] = useState([])
  const [exportProgress, setExportProgress] = useState({ current: 0, total: 0 })

  const [channels, setChannels] = useState([])
  const [selectedChannelIds, setSelectedChannelIds] = useState([])
  const [loadingChannels, setLoadingChannels] = useState(false)

  useEffect(() => {
    if (show) {
      setSelectedColumns([...DEFAULT_EXPORT_COLUMNS])
      setExportFormat('excel')
      setExportMode('all')
      setSkuInput('')
      setSelectedSkus([])
      setExportProgress({ current: 0, total: 0 })
      setSelectedChannelIds([])
    }
  }, [show])

  useEffect(() => {
    if (show && exportMode === 'by_channel' && channels.length === 0) {
      setLoadingChannels(true)
      apiClient.getChannels({ limit: 10000 })
        .then(data => {
          if (data?.channels) {
            setChannels(data.channels)
          }
        })
        .catch(err => console.error('Failed to load channels:', err))
        .finally(() => setLoadingChannels(false))
    }
  }, [show, exportMode, channels.length])

  useEffect(() => {
    const searchSkus = async () => {
      if (!skuInput.trim() || skuInput.length < 2) {
        setSearchResults([])
        return
      }

      try {
        const response = await apiClient.getProducts({ 
          search: skuInput, 
          per_page: 10,
          page: 1
        })
        if (response && response.products) {
          setSearchResults(response.products.filter(p => !selectedSkus.includes(p.sku)))
        }
      } catch (error) {
        console.error('Error searching SKUs:', error)
      }
    }

    const debounceTimer = setTimeout(searchSkus, 300)
    return () => clearTimeout(debounceTimer)
  }, [skuInput, selectedSkus])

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
    setSelectedColumns(Object.keys(EXPORT_COLUMNS))
  }

  const handleDeselectAll = () => {
    setSelectedColumns([])
  }

  const handleResetDefault = () => {
    setSelectedColumns([...DEFAULT_EXPORT_COLUMNS])
  }

  const handleAddSku = (sku) => {
    if (sku && !selectedSkus.includes(sku)) {
      setSelectedSkus(prev => [...prev, sku])
      setSkuInput('')
      setSearchResults([])
    }
  }

  const handleRemoveSku = (sku) => {
    setSelectedSkus(prev => prev.filter(s => s !== sku))
  }

  const handleAddSkuFromInput = () => {
    const sku = skuInput.trim()
    if (sku && !selectedSkus.includes(sku)) {
      handleAddSku(sku)
    }
  }

  const handleChannelToggle = (channelId) => {
    setSelectedChannelIds(prev =>
      prev.includes(channelId) ? prev.filter(id => id !== channelId) : [...prev, channelId]
    )
  }

  const handleSelectAllChannels = () => {
    setSelectedChannelIds(channels.map(ch => ch.id))
  }

  const handleDeselectAllChannels = () => {
    setSelectedChannelIds([])
  }

  const formatCellValue = (value, columnKey) => {
    if (value === null || value === undefined) return ''
    
    if (Array.isArray(value)) {
      if (columnKey === 'ecommerce_images') {
        return value.map(img => typeof img === 'string' ? img : img?.url).filter(Boolean).join(', ')
      }
      return value.join(', ')
    }
    
    if (typeof value === 'object') {
      if (columnKey === 'channels') {
        return value
      }
      if (columnKey === 'metafields') {
        return JSON.stringify(value)
      }
      return JSON.stringify(value)
    }
    
    if (typeof value === 'boolean') {
      return value ? 'Yes' : 'No'
    }
    
    return value
  }

  const fetchAllProducts = async () => {
    const products = []
    let page = 1
    const perPage = 100
    let total = 0

    do {
      const response = await apiClient.getProducts({ page, per_page: perPage })
      if (response && response.products) {
        products.push(...response.products)
        total = response.total || products.length
        setExportProgress({ current: products.length, total })
      }
      page++
    } while (products.length < total)

    return products
  }

  const fetchProductsBySkus = async (skus) => {
    const products = []
    setExportProgress({ current: 0, total: skus.length })
    
    for (let i = 0; i < skus.length; i++) {
      try {
        const product = await apiClient.getProduct(skus[i])
        if (product) {
          products.push(product)
        }
      } catch (error) {
        console.error(`Failed to fetch product ${skus[i]}:`, error)
      }
      setExportProgress({ current: i + 1, total: skus.length })
    }
    
    return products
  }

  const prepareExportData = (products, exportFmt) => {
    return products.map(product => {
      const row = {}
      selectedColumns.forEach(col => {
        const raw =
          col === 'metafields'
            ? normalizeProductMetafieldsMap(product.metafields)
            : product[col]
        let val = formatCellValue(raw, col)
        if (exportFmt === 'excel' && typeof val === 'object' && val !== null) {
          val = JSON.stringify(val, null, 2)
        }
        row[EXPORT_COLUMNS[col]?.label || col] = val
      })
      return row
    })
  }

  const autoSizeColumns = (data) => {
    if (!data.length) return []
    return Object.keys(data[0]).map(key => ({
      wch: Math.min(50, Math.max(key.length, ...data.map(row => String(row[key] || '').length).slice(0, 100)) + 2)
    }))
  }

  const exportToExcel = (data, filename) => {
    const safeData = safifySheetData(data)
    const worksheet = XLSX.utils.json_to_sheet(safeData)
    const workbook = XLSX.utils.book_new()
    XLSX.utils.book_append_sheet(workbook, worksheet, 'Products')
    worksheet['!cols'] = autoSizeColumns(safeData)
    XLSX.writeFile(workbook, filename)
  }

  const EXCEL_MAX_CELL_LENGTH = 32767

  const truncateCell = (value) => {
    if (typeof value === 'string' && value.length > EXCEL_MAX_CELL_LENGTH) {
      return value.substring(0, EXCEL_MAX_CELL_LENGTH - 3) + '...'
    }
    return value
  }

  const safifySheetData = (rows) =>
    rows.map(row => {
      const safe = {}
      for (const [k, v] of Object.entries(row)) {
        safe[k] = truncateCell(v)
      }
      return safe
    })

  const exportByChannelsToExcel = (channelSummaries, channelDetails, products, filename) => {
    const workbook = XLSX.utils.book_new()

    const sheet1Data = safifySheetData(channelSummaries.map(ch => ({
      'Channel ID': ch.channel_id,
      'Channel Name': ch.channel_name,
      'Country': ch.channel_country || '',
      'Min Price': ch.min_price,
      'Max Price': ch.max_price,
      'Products Count': ch.products_count,
      'Products (SKUs)': JSON.stringify(ch.products),
    })))
    const ws1 = XLSX.utils.json_to_sheet(sheet1Data)
    ws1['!cols'] = autoSizeColumns(sheet1Data)
    XLSX.utils.book_append_sheet(workbook, ws1, 'Channel Summary')

    // Sheet 2 – Channel Details (same columns as channels page export)
    const sheet2Keys = [
      'id', 'name', 'description', 'image_url', 'country',
      'authorized_brands', 'commisions', 'created_at', 'updated_at',
      'products_count', 'min_price', 'max_price'
    ]
    const sheet2Data = safifySheetData(channelDetails.map(ch => {
      const row = {}
      sheet2Keys.forEach(key => {
        let val = ch[key]
        if (key === 'min_price' || key === 'max_price') {
          val = typeof val === 'object' && val !== null && 'price' in val ? val.price : val
        }
        if (Array.isArray(val)) val = val.join(', ')
        else if (typeof val === 'object' && val !== null) val = JSON.stringify(val)
        else if (typeof val === 'boolean') val = val ? 'Yes' : 'No'
        else if ((key === 'created_at' || key === 'updated_at') && val) {
          try { val = new Date(val).toISOString() } catch { /* keep original */ }
        }
        row[key] = val ?? ''
      })
      return row
    }))
    const ws2 = XLSX.utils.json_to_sheet(sheet2Data)
    ws2['!cols'] = autoSizeColumns(sheet2Data)
    XLSX.utils.book_append_sheet(workbook, ws2, 'Channel Details')

    const sheet3Data = safifySheetData(prepareExportData(products, 'excel'))
    const ws3 = XLSX.utils.json_to_sheet(sheet3Data)
    ws3['!cols'] = autoSizeColumns(sheet3Data)
    XLSX.utils.book_append_sheet(workbook, ws3, 'Products')
    XLSX.writeFile(workbook, filename)
  }

  const exportToJson = (data, filename) => {
    const jsonString = JSON.stringify(data, null, 2)
    const blob = new Blob([jsonString], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
  }

  const handleExport = async () => {
    if (exportMode !== 'by_channel' && selectedColumns.length === 0) {
      showToast('Please select at least one column to export', 'warning')
      return
    }

    if (exportMode === 'selected' && selectedSkus.length === 0) {
      showToast('Please select at least one product SKU to export', 'warning')
      return
    }

    if (exportMode === 'by_channel' && selectedChannelIds.length === 0) {
      showToast('Please select at least one channel to export', 'warning')
      return
    }

    setLoading(true)
    try {
      const timestamp = new Date().toISOString().split('T')[0]

      if (exportMode === 'by_channel') {
        const response = await apiClient.getProductsByChannels(selectedChannelIds)
        const { channel_summaries, channel_details, products } = response

        if (channel_summaries.length === 0) {
          showToast('No data found for the selected channels', 'warning')
          return
        }

        const filename = `products_by_channel_export_${timestamp}`

        if (exportFormat === 'excel') {
          exportByChannelsToExcel(channel_summaries, channel_details, products, `${filename}.xlsx`)
          const totalProducts = products.length
          showToast(
            `Exported ${channel_summaries.length} channel(s) with ${totalProducts} product(s) to Excel`,
            'success'
          )
        } else {
          exportToJson({ channel_summaries, channel_details, products }, `${filename}.json`)
          showToast(
            `Exported ${channel_summaries.length} channel(s) to JSON`,
            'success'
          )
        }

        onHide()
        return
      }

      let products
      if (exportMode === 'all') {
        products = await fetchAllProducts()
      } else {
        products = await fetchProductsBySkus(selectedSkus)
      }

      if (products.length === 0) {
        showToast('No products to export', 'warning')
        return
      }

      const exportData = prepareExportData(products, exportFormat)
      const filename = `products_export_${timestamp}`

      if (exportFormat === 'excel') {
        exportToExcel(exportData, `${filename}.xlsx`)
        showToast(`Successfully exported ${products.length} products to Excel`, 'success')
      } else {
        exportToJson(exportData, `${filename}.json`)
        showToast(`Successfully exported ${products.length} products to JSON`, 'success')
      }

      onHide()
    } catch (error) {
      console.error('Export failed:', error)
      let userMessage = 'Failed to export products. Please try again.'
      if (error.message?.includes('32767') || error.message?.includes('Text length')) {
        userMessage = 'Some cell values are too large for Excel. Try exporting fewer channels or use JSON format instead.'
      } else if (error.message?.includes('fetch') || error.message?.includes('network')) {
        userMessage = 'Network error while fetching data. Please check your connection and try again.'
      } else if (error.status === 404) {
        userMessage = 'No data found for the selected channels.'
      }
      showToast(userMessage, 'error')
    } finally {
      setLoading(false)
      setExportProgress({ current: 0, total: 0 })
    }
  }

  return (
    <Modal show={show} onHide={onHide} size="lg">
      <Modal.Header closeButton>
        <Modal.Title>
          <i className="bi bi-download me-2"></i>
          Export Products
        </Modal.Title>
      </Modal.Header>
      <Modal.Body>
        <Tab.Container activeKey={exportMode} onSelect={(k) => setExportMode(k)}>
          <Nav variant="tabs" className="mb-3">
            <Nav.Item>
              <Nav.Link eventKey="all">
                <i className="bi bi-collection me-1"></i>
                Export All Products
              </Nav.Link>
            </Nav.Item>
            <Nav.Item>
              <Nav.Link eventKey="selected">
                <i className="bi bi-ui-checks me-1"></i>
                Export Selected Products (by SKU)
              </Nav.Link>
            </Nav.Item>
            <Nav.Item>
              <Nav.Link eventKey="by_channel">
                <i className="bi bi-diagram-3 me-1"></i>
                Products by Channel
              </Nav.Link>
            </Nav.Item>
          </Nav>

          <Tab.Content>
            <Tab.Pane eventKey="all">
              <p className="text-muted mb-0">
                All products in the database will be exported.
              </p>
            </Tab.Pane>

            <Tab.Pane eventKey="selected">
              <div className="border rounded p-3 bg-light">
                <InputGroup className="mb-2">
                  <Form.Control
                    type="text"
                    placeholder="Search or enter SKU..."
                    value={skuInput}
                    onChange={(e) => setSkuInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault()
                        handleAddSkuFromInput()
                      }
                    }}
                  />
                  <Button variant="outline-primary" onClick={handleAddSkuFromInput}>
                    <i className="bi bi-plus"></i> Add
                  </Button>
                </InputGroup>

                {searchResults.length > 0 && (
                  <ListGroup className="mb-2" style={{ maxHeight: '150px', overflowY: 'auto' }}>
                    {searchResults.map(product => (
                      <ListGroup.Item 
                        key={product.sku}
                        action
                        onClick={() => handleAddSku(product.sku)}
                        className="d-flex justify-content-between align-items-center py-2"
                      >
                        <div>
                          <strong>{product.sku}</strong>
                          <span className="text-muted ms-2">{product.title?.substring(0, 40)}...</span>
                        </div>
                        <i className="bi bi-plus-circle text-primary"></i>
                      </ListGroup.Item>
                    ))}
                  </ListGroup>
                )}

                {selectedSkus.length > 0 && (
                  <div className="mt-2">
                    <small className="text-muted mb-2 d-block">
                      {selectedSkus.length} product(s) selected:
                    </small>
                    <div className="d-flex flex-wrap gap-1">
                      {selectedSkus.map(sku => (
                        <Badge 
                          key={sku} 
                          bg="primary" 
                          className="d-flex align-items-center gap-1 py-2 px-2"
                        >
                          {sku}
                          <i 
                            className="bi bi-x-circle ms-1" 
                            style={{ cursor: 'pointer' }}
                            onClick={() => handleRemoveSku(sku)}
                          ></i>
                        </Badge>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </Tab.Pane>

            <Tab.Pane eventKey="by_channel">
              <div className="border rounded p-3 bg-light">
                {loadingChannels ? (
                  <div className="text-center py-3">
                    <Spinner animation="border" size="sm" className="me-2" />
                    Loading channels...
                  </div>
                ) : channels.length === 0 ? (
                  <p className="text-muted mb-0">No channels found.</p>
                ) : (
                  <>
                    <div className="d-flex justify-content-between align-items-center mb-3">
                      <Badge bg="secondary">
                        {selectedChannelIds.length} / {channels.length} channel(s) selected
                      </Badge>
                      <div className="d-flex gap-2">
                        <Button variant="outline-primary" size="sm" onClick={handleSelectAllChannels}>
                          Select All
                        </Button>
                        <Button variant="outline-secondary" size="sm" onClick={handleDeselectAllChannels}>
                          Deselect All
                        </Button>
                      </div>
                    </div>
                    <div style={{ maxHeight: '200px', overflowY: 'auto' }}>
                      {channels.map(ch => (
                        <Form.Check
                          key={ch.id}
                          type="checkbox"
                          id={`channel-sel-${ch.id}`}
                          label={
                            <span>
                              {ch.name}
                              {ch.country && (
                                <small className="text-muted ms-2">({ch.country})</small>
                              )}
                            </span>
                          }
                          checked={selectedChannelIds.includes(ch.id)}
                          onChange={() => handleChannelToggle(ch.id)}
                          className="mb-2"
                        />
                      ))}
                    </div>
                  </>
                )}
              </div>
              <small className="text-muted d-block mt-2">
                <i className="bi bi-info-circle me-1"></i>
                Excel export will include 3 sheets: Channel Summary, Channel Details, and Products.
              </small>
            </Tab.Pane>
          </Tab.Content>
        </Tab.Container>

        {/* Column Selection – hidden for by_channel because Sheet 3 uses the column picker too */}
        <div className="mb-4 mt-4">
          <h6 className="mb-3">
            <i className="bi bi-columns-gap me-2"></i>
            Select Columns to Export
            {exportMode === 'by_channel' && (
              <small className="text-muted ms-2">(applies to Products sheet)</small>
            )}
          </h6>
          <div className="d-flex justify-content-between align-items-center mb-3">
            <div>
              <Badge bg="secondary">{selectedColumns.length} columns selected</Badge>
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

          <div style={{ maxHeight: '200px', overflowY: 'auto' }} className="border rounded p-3">
            <Row>
              {Object.entries(EXPORT_COLUMNS).map(([key, config]) => (
                <Col md={6} key={key} className="mb-2">
                  <Form.Check
                    type="checkbox"
                    id={`export-col-${key}`}
                    label={config.label}
                    checked={selectedColumns.includes(key)}
                    onChange={() => handleColumnToggle(key)}
                  />
                </Col>
              ))}
            </Row>
          </div>
        </div>

        <div className="mb-3">
          <h6 className="mb-3">
            <i className="bi bi-file-earmark me-2"></i>
            Export Format
          </h6>
          <div className="d-flex gap-4">
            <Form.Check
              type="radio"
              id="format-excel"
              name="exportFormat"
              label={
                <span>
                  <i className="bi bi-file-earmark-excel text-success me-1"></i>
                  Excel (.xlsx)
                </span>
              }
              checked={exportFormat === 'excel'}
              onChange={() => setExportFormat('excel')}
            />
            <Form.Check
              type="radio"
              id="format-json"
              name="exportFormat"
              label={
                <span>
                  <i className="bi bi-filetype-json text-warning me-1"></i>
                  JSON (.json)
                </span>
              }
              checked={exportFormat === 'json'}
              onChange={() => setExportFormat('json')}
            />
          </div>
        </div>

        {loading && exportProgress.total > 0 && (
          <div className="mt-3">
            <div className="progress">
              <div 
                className="progress-bar progress-bar-striped progress-bar-animated" 
                role="progressbar" 
                style={{ width: `${(exportProgress.current / exportProgress.total) * 100}%` }}
              >
                {exportProgress.current} / {exportProgress.total}
              </div>
            </div>
            <small className="text-muted mt-1 d-block text-center">
              Fetching products...
            </small>
          </div>
        )}
      </Modal.Body>
      <Modal.Footer>
        <Button variant="secondary" onClick={onHide} disabled={loading}>
          Cancel
        </Button>
        <Button variant="primary" onClick={handleExport} disabled={loading}>
          {loading ? (
            <>
              <Spinner animation="border" size="sm" className="me-2" />
              Exporting...
            </>
          ) : (
            <>
              <i className="bi bi-download me-2"></i>
              Export {exportFormat === 'excel' ? 'to Excel' : 'to JSON'}
            </>
          )}
        </Button>
      </Modal.Footer>
    </Modal>
  )
}

export default ExportProductsModal
