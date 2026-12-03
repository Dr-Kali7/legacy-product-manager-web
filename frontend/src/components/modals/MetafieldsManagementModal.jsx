import React, { useState, useEffect, useRef } from 'react'
import { Modal, Button, Form, Alert, InputGroup } from 'react-bootstrap'
import apiClient from '../../services/api'
import { useApp } from '../../contexts/AppContext'
import { useSettings } from '../../contexts/SettingsContext'
import {
  formatMetafieldLabel,
  metafieldTypeSupportsChoices,
  normalizeCategoryMetafieldDefinition,
  normalizeCategoryMetafieldIds,
  SHOPIFY_JSON_OBJECT_METAFIELD_TYPES,
  SHOPIFY_REFERENCE_METAFIELD_TYPES,
} from '../../utils/metafieldTypes'
import { normalizeProductMetafieldsMap } from '../../utils/productMetafields'

const metafieldsModalCache = new Map()
const DEFINITION_METADATA_KEYS = new Set([
  'value_type',
  'source',
  'shopify_type',
  'value_options',
  'shopify_locales',
  'shopify_name',
  'shopify_locale',
  'default_value',
])

const findCategoryInTree = (nodes, categoryId) => {
  const target = String(categoryId || '').trim()
  for (const node of nodes || []) {
    if (String(node.id) === target) {
      return node
    }
    const found = findCategoryInTree(node.children || [], categoryId)
    if (found) {
      return found
    }
  }
  return null
}

const isEditableProductMetafieldKey = (key) =>
  !DEFINITION_METADATA_KEYS.has(String(key || '').trim().toLowerCase())

const pickEditableProductMetafields = (metafieldsMap) => {
  const normalized = normalizeProductMetafieldsMap(metafieldsMap)
  return Object.fromEntries(
    Object.entries(normalized).filter(([key]) => isEditableProductMetafieldKey(key))
  )
}

function MetafieldsManagementModal({ show, onHide, productSku, metafields, onMetafieldsChange }) {
  const { showToast, showLoading, hideLoading } = useApp()
  const { settings, preferences } = useSettings()
  const [currentMetafields, setCurrentMetafields] = useState({})
  const [metafieldDefinitions, setMetafieldDefinitions] = useState({})
  const [metafieldLabels, setMetafieldLabels] = useState({})
  const [categoryId, setCategoryId] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const closeTimeoutRef = useRef(null)
  const loadRequestRef = useRef(0)

  useEffect(() => () => {
    if (closeTimeoutRef.current) {
      clearTimeout(closeTimeoutRef.current)
    }
  }, [])

  const normalizeMetafieldKey = (key) =>
    String(key || '')
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9_]+/g, '_')
      .replace(/_+/g, '_')
      .replace(/^_+|_+$/g, '')

  useEffect(() => {
    if (show && productSku) {
      const currentLanguage = settings?.general?.language || preferences?.language || 'en'
      const cacheKey = `${productSku}:${currentLanguage}`
      const cachedState = metafieldsModalCache.get(cacheKey)

      if (cachedState) {
        setCurrentMetafields(pickEditableProductMetafields(cachedState.currentMetafields || {}))
        setMetafieldDefinitions(cachedState.metafieldDefinitions || {})
        setMetafieldLabels(cachedState.metafieldLabels || {})
        setCategoryId(cachedState.categoryId || '')
        setLoading(false)
        loadMetafields({ silent: true })
      } else {
        setCurrentMetafields({})
        setMetafieldDefinitions({})
        loadMetafields()
      }
    } else {
      setCurrentMetafields({})
      setMetafieldDefinitions({})
      setMetafieldLabels({})
      setCategoryId('')
      setLoading(false)
    }
  }, [show, productSku, metafields, settings?.general?.language, preferences?.language])

  const loadMetafields = async ({ silent = false } = {}) => {
    const requestId = loadRequestRef.current + 1
    loadRequestRef.current = requestId

    try {
      if (!silent) {
        setLoading(true)
      }
      const currentLanguage = settings?.general?.language || preferences?.language || 'en'
      const product = await apiClient.getProduct(productSku, { lang: currentLanguage })
      if (requestId !== loadRequestRef.current) {
        return
      }
      const productMetafields = pickEditableProductMetafields({
        ...(metafields || {}),
        ...(product.metafields || {}),
      })
      const resolvedCategoryId = String(product.category_id || '').trim()
      setCategoryId(resolvedCategoryId)

      if (!resolvedCategoryId) {
        setCurrentMetafields({})
        setMetafieldDefinitions({})
        setMetafieldLabels({})
        return
      }

      const categoriesResponse = await apiClient.getCategoryManagementCategories({
        lang: currentLanguage,
      })
      const categories = categoriesResponse?.categories || []
      const matchingCategory = findCategoryInTree(categories, resolvedCategoryId)
      const mfIds = normalizeCategoryMetafieldIds(matchingCategory?.metafields)

      let definitionsLookup = {}
      if (mfIds.length) {
        const mfIndex = await apiClient.getMetafields()
        definitionsLookup = Object.fromEntries((mfIndex.metafields || []).map((m) => [m.id, m]))
      }

      const normalizedMetafields = {}
      const normalizedDefinitions = {}
      const labels = {}
      mfIds.filter(isEditableProductMetafieldKey).forEach((key) => {
        const doc = definitionsLookup[key]
        const definition = doc
          ? normalizeCategoryMetafieldDefinition({
              shopify_type: doc.shopify_type,
              value_type: doc.value_type,
              default_value: doc.default_value,
              value_options: doc.value_options,
              source: doc.source,
            })
          : normalizeCategoryMetafieldDefinition({})
        const normalizedKey = normalizeMetafieldKey(key)
        normalizedDefinitions[key] = definition
        labels[key] = doc?.name ? String(doc.name) : key
        normalizedMetafields[key] =
          productMetafields[key] ??
          productMetafields[normalizedKey] ??
          definition.default_value ??
          ''
      })

      setCurrentMetafields(normalizedMetafields)
      setMetafieldDefinitions(normalizedDefinitions)
      setMetafieldLabels(labels)
      metafieldsModalCache.set(`${productSku}:${currentLanguage}`, {
        currentMetafields: normalizedMetafields,
        metafieldDefinitions: normalizedDefinitions,
        metafieldLabels: labels,
        categoryId: resolvedCategoryId,
      })
    } catch (error) {
      if (requestId !== loadRequestRef.current) {
        return
      }
      console.error('Failed to load metafields:', error)
      setCategoryId('')
      setCurrentMetafields({})
      setMetafieldDefinitions({})
      setMetafieldLabels({})
    } finally {
      if (requestId === loadRequestRef.current && !silent) {
        setLoading(false)
      }
    }
  }

  const handleSave = async (event) => {
    if (event) {
      event.preventDefault()
      event.stopPropagation()
    }

    try {
      setLoading(true)
      showLoading('Saving metafields...')
      const currentLanguage = settings?.general?.language || preferences?.language || 'en'
      const editableMetafields = pickEditableProductMetafields(currentMetafields)
      await apiClient.updateProduct(productSku, {
        metafields: editableMetafields,
        lang: currentLanguage,
      })
      metafieldsModalCache.set(`${productSku}:${currentLanguage}`, {
        currentMetafields: editableMetafields,
        metafieldDefinitions,
        metafieldLabels,
        categoryId,
      })
      onMetafieldsChange(editableMetafields)
      // Clear cache to ensure fresh data on next load
      apiClient.clearCache()
      showToast('Metafields saved successfully', 'success')
      // Delay close slightly so the save-button click cannot fall through
      // to the parent Product modal's submit button underneath.
      if (document.activeElement instanceof HTMLElement) {
        document.activeElement.blur()
      }
      closeTimeoutRef.current = setTimeout(() => {
        onHide()
      }, 150)
    } catch (error) {
      console.error('Failed to save metafields:', error)
      showToast(error.message || 'Failed to save metafields', 'error')
    } finally {
      setLoading(false)
      hideLoading()
    }
  }

  const renderMetafieldInput = (key, definition, value) => {
    const shopifyType = definition.shopify_type || 'multi_line_text_field'
    const commonProps = {
      size: 'sm',
      value: value ?? '',
      onChange: (e) => {
        setCurrentMetafields((prev) => ({
          ...prev,
          [key]: e.target.value,
        }))
      },
    }

    if (metafieldTypeSupportsChoices(shopifyType) && (definition.value_options || []).length > 0) {
      return (
        <Form.Select {...commonProps}>
          <option value="">Select option...</option>
          {definition.value_options.map((option) => (
            <option key={option} value={option}>
              {option}
            </option>
          ))}
          {value && !definition.value_options.includes(value) && (
            <option value={value}>{value}</option>
          )}
        </Form.Select>
      )
    }

    if (shopifyType === 'single_line_text_field') {
      return (
        <Form.Control
          {...commonProps}
          type="text"
          placeholder={`Enter ${formatMetafieldLabel(metafieldLabels[key] || key).toLowerCase()}...`}
        />
      )
    }

    if (shopifyType === 'multi_line_text_field') {
      return (
        <Form.Control
          {...commonProps}
          as="textarea"
          rows={1}
          maxLength={25000}
          placeholder={`Enter ${formatMetafieldLabel(metafieldLabels[key] || key).toLowerCase()}...`}
        />
      )
    }

    if (shopifyType === 'boolean') {
      return (
        <Form.Select {...commonProps}>
          <option value="">Select value...</option>
          <option value="true">True</option>
          <option value="false">False</option>
        </Form.Select>
      )
    }

    if (shopifyType === 'number_integer') {
      return (
        <Form.Control
          {...commonProps}
          type="number"
          step="1"
          placeholder="Enter integer..."
        />
      )
    }

    if (shopifyType === 'number_decimal') {
      return (
        <Form.Control
          {...commonProps}
          type="number"
          step="any"
          placeholder="Enter decimal..."
        />
      )
    }

    if (shopifyType === 'url') {
      return (
        <Form.Control
          {...commonProps}
          type="url"
          placeholder="https://example.com"
        />
      )
    }

    if (shopifyType === 'date') {
      return (
        <Form.Control
          {...commonProps}
          type="date"
        />
      )
    }

    if (shopifyType === 'color') {
      const pickerValue = /^#(?:[0-9a-fA-F]{6})$/.test(String(value || ''))
        ? String(value)
        : '#000000'

      return (
        <InputGroup size="sm">
          <Form.Control
            type="color"
            value={pickerValue}
            onChange={(e) => {
              setCurrentMetafields((prev) => ({
                ...prev,
                [key]: e.target.value.toUpperCase(),
              }))
            }}
            style={{ maxWidth: '52px' }}
          />
          <Form.Control
            {...commonProps}
            type="text"
            placeholder="#RRGGBB"
          />
        </InputGroup>
      )
    }

    if (
      shopifyType.startsWith('list.')
      || SHOPIFY_JSON_OBJECT_METAFIELD_TYPES.has(shopifyType)
      || shopifyType === 'json'
    ) {
      return (
        <Form.Control
          {...commonProps}
          as="textarea"
          rows={4}
          maxLength={25000}
          spellCheck={false}
          placeholder={
            shopifyType.startsWith('list.')
              ? 'JSON array, e.g. ["a","b"]'
              : 'JSON value…'
          }
        />
      )
    }

    if (SHOPIFY_REFERENCE_METAFIELD_TYPES.has(shopifyType)) {
      return (
        <Form.Control
          {...commonProps}
          type="text"
          placeholder="gid://shopify/…"
        />
      )
    }

    if (shopifyType === 'date_time') {
      return (
        <Form.Control
          {...commonProps}
          type="text"
          placeholder="2024-01-01T12:30:00"
        />
      )
    }

    if (shopifyType === 'id') {
      return (
        <Form.Control
          {...commonProps}
          type="text"
          maxLength={255}
          placeholder="Unique single-line value…"
        />
      )
    }

    return (
      <Form.Control
        {...commonProps}
        as="textarea"
        rows={1}
        maxLength={25000}
        placeholder={`Enter ${formatMetafieldLabel(metafieldLabels[key] || key).toLowerCase()}...`}
      />
    )
  }

  return (
    <Modal show={show} onHide={onHide} size="lg">
      <Modal.Header closeButton>
        <Modal.Title>Manage Metafields</Modal.Title>
      </Modal.Header>
      <Modal.Body>
        {error && (
          <Alert variant="danger" dismissible onClose={() => setError('')}>
            <i className="bi bi-exclamation-triangle"></i> {error}
          </Alert>
        )}

        <Alert variant="info" className="mb-3">
          <i className="bi bi-info-circle me-1"></i>
          Metafield definitions are managed in <strong>Settings → Metafields</strong> and assigned per category in{' '}
          <strong>Settings → Categories</strong>. You can edit product values only here.
          Values are stored on the product as category-bound attributes (EAV); Shopify sync uses the{' '}
          <strong>Category Attributes</strong> list on each store when that store is configured.
        </Alert>

        {!categoryId && (
          <Alert variant="warning">
            <i className="bi bi-exclamation-triangle me-1"></i>
            This product has no category assigned. Assign a category first to edit metafields.
          </Alert>
        )}
        <div>
          {Object.keys(currentMetafields).length === 0 ? (
            <div className="text-muted text-center py-3">
              <i className="bi bi-tags"></i>
              <p className="mb-0">No metafields available for this product</p>
            </div>
          ) : (
            <div className="border rounded overflow-hidden">
              {Object.entries(currentMetafields).map(([key, value], index) => {
                const definition = metafieldDefinitions[key] || normalizeCategoryMetafieldDefinition()
                const sourceLabel = definition.source === 'shopify'
                  ? `Shopify${definition.shopify_locale ? ` (${definition.shopify_locale})` : ''}`
                  : 'PIM'

                return (
                  <div
                    key={key}
                    className={`px-3 py-2 ${index < Object.keys(currentMetafields).length - 1 ? 'border-bottom' : ''}`}
                  >
                    <div className="row g-2 align-items-center">
                      <div className="col-md-3">
                        <div className="fw-semibold">{metafieldLabels[key] || formatMetafieldLabel(key)}</div>
                        <div className="text-muted small">Source: {sourceLabel}</div>
                      </div>
                      <div className="col-md-9">
                        {renderMetafieldInput(key, definition, value)}
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </Modal.Body>
      <Modal.Footer>
        <Button type="button" variant="secondary" onClick={onHide} disabled={loading}>
          Close
        </Button>
        <Button type="button" variant="primary" onClick={handleSave} disabled={loading}>
          {loading ? 'Saving...' : 'Save Changes'}
        </Button>
      </Modal.Footer>
    </Modal>
  )
}

export default MetafieldsManagementModal

