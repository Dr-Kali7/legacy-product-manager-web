import React from 'react'
import { Table, Badge, Button } from 'react-bootstrap'
import { formatCurrency } from '../../utils/helpers'
import apiClient from '../../services/api'
import { normalizeProductMetafieldsMap } from '../../utils/productMetafields'

// Helper to extract URL from ecommerce_image (handles both string and {url, alt_text} formats)
const getImageUrl = (img) => (typeof img === 'string' ? img : img?.url)

const getPrimaryProductImageUrl = (product) => {
  if (product.ecommerce_images && product.ecommerce_images.length > 0) {
    return getImageUrl(product.ecommerce_images[0])
  }

  return product.picture_url || (product.real_img_link && product.real_img_link[0])
}

const COLUMN_CONFIG = {
  'image': {
    label: 'Image',
    sortable: false,
    render: (product) => {
      const imageUrl = getPrimaryProductImageUrl(product)
      if (imageUrl) {
        return (
          <img
            src={apiClient.addCacheBuster(imageUrl)}
            alt={product.sku}
            style={{ width: '50px', height: '50px', objectFit: 'cover' }}
            onError={(e) => {
              e.target.style.display = 'none'
            }}
          />
        )
      }

      return (
        <div
          className="product-image-placeholder d-flex align-items-center justify-content-center"
          style={{ width: '50px', height: '50px' }}
        >
          <i className="bi bi-image"></i>
        </div>
      )
    },
  },
  'sku': { label: 'SKU', sortable: true, render: (product) => (
    <div>
      <strong>{product.is_family ? '' : (product.sku || 'N/A')}</strong>
      {product.is_family && (
        <Badge bg="primary" title="Combined product">
          <i className="bi bi-boxes me-1"></i>
          {product.family_member_count || 0} variants
        </Badge>
      )}
    </div>
  )},
  'title': { label: 'Title', sortable: true, render: (product) => (
    <div className="text-truncate" style={{ maxWidth: '200px' }} title={product.title}>
      {product.title || 'N/A'}
    </div>
  )},
  'title_MKTP_variants': { label: 'Marketplace Titles', sortable: false, render: (product) => {
    const variants = product.title_MKTP_variants || []
    if (variants.length === 0) return 'N/A'
    const displayTitle = variants[0] || ''
    const moreCount = variants.length - 1
    return (
      <div className="text-truncate" style={{ maxWidth: '200px' }} title={variants.join('\n')}>
        {displayTitle}
        {moreCount > 0 && <Badge bg="secondary" className="ms-1">+{moreCount}</Badge>}
      </div>
    )
  }},
  'brand': { label: 'Brand', sortable: true, render: (product) => product.brand || 'N/A' },
  'categorie': { label: 'Category', sortable: true, render: (product) => product.categorie || 'N/A' },
  'pa': { label: 'Price', sortable: true, render: (product) => formatCurrency(product.pa) },
  'stock': { label: 'Stock', sortable: true, render: (product) => {
    const stock = product.stock ?? 0
    const badgeClass = stock > 10 ? 'bg-success' : stock > 0 ? 'bg-warning' : 'bg-danger'
    return <Badge bg={badgeClass === 'bg-success' ? 'success' : badgeClass === 'bg-warning' ? 'warning' : 'danger'}>{stock}</Badge>
  }},
  'weight': { label: 'Weight', sortable: false, render: (product) => product.weight ? `${product.weight}g` : 'N/A' },
  'length': { label: 'Length', sortable: false, render: (product) => product.length || 'N/A' },
  'width': { label: 'Width', sortable: false, render: (product) => product.width || 'N/A' },
  'height': { label: 'Height', sortable: false, render: (product) => product.height || 'N/A' },
  'measurement': { label: 'Measurement', sortable: false, render: (product) => product.measurement || 'N/A' },
  'channels': { label: 'Channels', sortable: false, render: (product) => {
    if (product.channels && Object.keys(product.channels).length > 0) {
      // Handle both old format (boolean) and new format ({enabled, min_price, max_price})
      const enabledChannels = Object.entries(product.channels)
        .filter(([_, value]) => {
          if (typeof value === 'boolean') return value
          return value?.enabled === true
        })
        .map(([channel]) => channel)
      
      if (enabledChannels.length === 0) return 'N/A'

      const displayCount = 2
      const displayChannels = enabledChannels.slice(0, displayCount)
      const moreCount = enabledChannels.length - displayCount

      return (
        <div className="d-flex flex-wrap gap-1">
          {displayChannels.map((channel) => (
            <Badge key={channel} bg="primary" className="small">
              {channel}
            </Badge>
          ))}
          {moreCount > 0 && (
            <Badge bg="secondary" className="small" title={enabledChannels.slice(displayCount).join(', ')}>
              +{moreCount}
            </Badge>
          )}
        </div>
      )
    }
    return 'N/A'
  }},
  'is_dangerous': { label: 'Safety', sortable: true, render: (product) => (
    product.is_dangerous ? <Badge bg="danger">Dangerous</Badge> : <Badge bg="success">Safe</Badge>
  )},
  'is_dropshipping': { label: 'Dropshipping', sortable: false, render: (product) => (
    product.is_dropshipping ? <Badge bg="info">Dropshipping</Badge> : <Badge bg="secondary">Not Dropshipping</Badge>
  )},
  'is_clearance': { label: 'Clearance', sortable: false, render: (product) => (
    product.is_clearance
      ? <Badge bg="warning" className="text-dark">Clearance</Badge>
      : <Badge bg="light" className="text-secondary">Regular</Badge>
  )},
  'picture_url': { label: 'E-commerce Images', sortable: false, render: (product) => {
    const hasEcommerceImages = product.ecommerce_images && product.ecommerce_images.length > 0
    const imageUrl = getPrimaryProductImageUrl(product)
    if (!imageUrl) return 'N/A'
    const count = hasEcommerceImages ? product.ecommerce_images.length : 1
    return (
      <>
        <a href={apiClient.addCacheBuster(imageUrl)} target="_blank" rel="noopener noreferrer">View Image</a>
        {count > 1 && ` +${count - 1} more`}
      </>
    )
  }},
  'real_img_link': { label: 'Logistics Images', sortable: false, render: (product) => {
    if (!product.real_img_link || product.real_img_link.length === 0) return 'N/A'
    if (product.real_img_link.length === 1) return <a href={apiClient.addCacheBuster(product.real_img_link[0])} target="_blank" rel="noopener noreferrer">View Image</a>
    return <><a href={apiClient.addCacheBuster(product.real_img_link[0])} target="_blank" rel="noopener noreferrer">View Image</a>{` +${product.real_img_link.length - 1} more`}</>
  }},
  'barcode': { label: 'Barcodes', sortable: false, render: (product) => {
    if (product.barcode && product.barcode.length > 0) {
      return (
        <div className="d-flex flex-wrap gap-1">
          {product.barcode.slice(0, 2).map((barcode, idx) => (
            <Badge key={idx} bg="secondary" className="small">
              {barcode}
            </Badge>
          ))}
          {product.barcode.length > 2 && (
            <Badge bg="secondary" className="small">
              +{product.barcode.length - 2}
            </Badge>
          )}
        </div>
      )
    }
    return 'N/A'
  }},
  'batchcode': { label: 'Batch Code', sortable: false, render: (product) => product.batchcode || 'N/A' },
  'metafields': { label: 'Metafields', sortable: false, render: (product) => {
    const merged = normalizeProductMetafieldsMap(product.metafields)
    const keys = Object.keys(merged)
    if (keys.length > 0) {
      return (
        <div className="d-flex flex-wrap gap-1">
          <Badge bg="info" className="small">{keys[0]}</Badge>
          {keys.length > 1 && <Badge bg="secondary" className="small">+{keys.length - 1}</Badge>}
        </div>
      )
    }
    return 'N/A'
  }},
  'desc_shopify': { label: 'Shopify Description', sortable: false, render: (product) => {
    if (!product.desc_shopify) return 'N/A'
    return <div className="text-truncate" style={{ maxWidth: '200px' }} title={product.desc_shopify}>
      {product.desc_shopify.length > 50 ? `${product.desc_shopify.substring(0, 50)}...` : product.desc_shopify}
    </div>
  }},
}

function ProductTable({
  products,
  sortField,
  sortDirection,
  visibleColumns,
  onSort,
  onEdit,
  onDelete,
  combiningSku = null,
}) {
  const getSortIcon = (field) => {
    if (sortField !== field) {
      return <i className="bi bi-arrow-down-up sort-icon"></i>
    }
    if (sortDirection === 'asc') {
      return <i className="bi bi-arrow-up sort-icon"></i>
    }
    return <i className="bi bi-arrow-down sort-icon"></i>
  }

  const getSortClass = (field) => {
    if (sortField === field) {
      return `sortable active ${sortDirection}`
    }
    return 'sortable'
  }

  const columnsToShow = visibleColumns && visibleColumns.length > 0
    ? visibleColumns.filter(col => COLUMN_CONFIG[col])
    : ['sku', 'title', 'brand', 'categorie', 'pa', 'stock', 'channels', 'is_dangerous', 'is_dropshipping', 'is_clearance', 'barcode']

  return (
    <div className="table-responsive">
      <Table striped hover id="products-table">
        <thead>
          <tr>
            {columnsToShow.map((columnKey) => {
              const config = COLUMN_CONFIG[columnKey]
              if (!config) return null

              if (config.sortable) {
                return (
                  <th
                    key={columnKey}
                    className={getSortClass(columnKey)}
                    onClick={() => onSort(columnKey)}
                    style={{ cursor: 'pointer' }}
                  >
                    {config.label}
                    {getSortIcon(columnKey)}
                  </th>
                )
              }

              return (
                <th key={columnKey}>
                  {config.label}
                </th>
              )
            })}
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {products.length === 0 ? (
            <tr>
              <td colSpan={columnsToShow.length + 1} className="text-center py-4">
                <p className="text-muted mb-0">No products found</p>
              </td>
            </tr>
          ) : (
            products.map((product) => {
              const isCombining = combiningSku && product.sku === combiningSku
              return (
              <tr
                key={product.sku || product.id}
                onClick={() => !isCombining && onEdit(product)}
                style={{ cursor: isCombining ? 'wait' : 'pointer', opacity: isCombining ? 0.6 : 1 }}
              >
                {columnsToShow.map((columnKey, index) => {
                  const config = COLUMN_CONFIG[columnKey]
                  if (!config) return null
                  return (
                    <td key={columnKey}>
                      {isCombining && index === 0 && (
                        <span className="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
                      )}
                      {config.render(product)}
                    </td>
                  )
                })}
                <td>
                  <div className="d-flex gap-1">
                    <Button
                      variant="outline-primary"
                      size="sm"
                      title="Edit product"
                      disabled={isCombining}
                      onClick={(e) => {
                        e.stopPropagation()
                        onEdit(product)
                      }}
                    >
                      <i className="bi bi-pencil"></i>
                    </Button>
                    {!product.is_family && (
                      <Button
                        variant="outline-danger"
                        size="sm"
                        onClick={(e) => {
                          e.stopPropagation()
                          onDelete(product)
                        }}
                      >
                        <i className="bi bi-trash"></i>
                      </Button>
                    )}
                  </div>
                </td>
              </tr>
              )
            })
          )}
        </tbody>
      </Table>
    </div>
  )
}

export default ProductTable
