import React, { useState } from 'react'
import { Form, Row, Col, Button } from 'react-bootstrap'

const COUNTRY_LANG_MAP = {
  France: 'fr',
  Germany: 'de',
  Italy: 'it',
  Spain: 'es',
  'United Kingdom': 'en',
}
const SHOPIFY_SUFFIX_MAP = {
  'Grossiste Parfums Aubervilliers': 'aubervilliers',
  'Dupe of Perfumes': 'dupemine',
}

export function getChannelLangKey(channel) {
  const nameKey = SHOPIFY_SUFFIX_MAP[channel.name]
  if (nameKey) return nameKey.toLowerCase()
  const langKey = COUNTRY_LANG_MAP[channel.country]
  return langKey ? langKey.toLowerCase() : null
}

function ProductChannelsSelector({
  allChannels,
  selectedChannels,
  onChange,
  productSku,
  onPushProduct,
  pushingChannelId = null,
  pushingAllChannels = false,
  ecommerceImages = [],
  channelImages = {},
  onChannelImagesChange,
  canEditPrices = false,
  familyVariants = [],
  variantOwnImages = {},
  variantSelectedImages = {},
  onVariantImageToggle,
  variantOwnChannels = {},
  onVariantChannelPriceChange,
  onPushProductWithVariants,
  pushingVariantsChannelId = null,
}) {
  // "Include Variants" (checklist + pricing + push button) is collapsed by default per
  // channel — this row is primarily for pushing the currently-opened product itself, so the
  // full variants list shouldn't always be sitting open. Selections (variantPushSelection)
  // live in the parent and are untouched by this purely-visual toggle, so collapsing never
  // loses a checked variant.
  const [expandedVariantsChannels, setExpandedVariantsChannels] = useState({})
  const toggleVariantsExpanded = (channelId) => {
    setExpandedVariantsChannels((prev) => ({ ...prev, [channelId]: !prev[channelId] }))
  }

  // Whether the primary product's own dedicated (green) image slot was just cleared and
  // hasn't been repicked yet. Kept local/UI-only, not embedded in `channelImages` itself,
  // since that state is sent to the backend directly from other places in the parent.
  const [primaryDedicatedCleared, setPrimaryDedicatedCleared] = useState({})

  // The "Include Variants" checkbox IS that variant's own channels[channelName].enabled —
  // not a separate local-only selection — so it always reflects real Firestore state.
  const isVariantChannelEnabled = (variant, channelName) => {
    const data = variantOwnChannels[variant.sku]?.[channelName]
    return typeof data === 'boolean' ? data : !!data?.enabled
  }

  // Returns the explicit selection list, or null if none set.
  const getExplicitUrls = (channelName) => channelImages[channelName] ?? null

  // Returns the effective selection: explicit if set, otherwise images already on Shopify for
  // this channel. Clicking toggles within this effective set so green images are preserved by
  // default and users can't accidentally wipe all images by starting from an empty selection.
  const getEffectiveUrls = (channel) => {
    const explicit = getExplicitUrls(channel.name)
    if (explicit != null) return explicit
    const langKey = getChannelLangKey(channel)
    if (!langKey) return []
    return ecommerceImages
      .filter((img) => !!img.shopify_media_ids?.[langKey])
      .map((img) => img.url)
  }

  // Same dedicated/extra model as the family-variant picker (see handleVariantImageToggle in
  // ProductModal.jsx): unchecking the dedicated (green) image clears the slot instead of
  // silently handing it to the next image, and only the next NEW pick reclaims it.
  const handleChannelImageToggle = (channel, imageUrl) => {
    const effective = getEffectiveUrls(channel)
    const isSelected = effective.includes(imageUrl)
    if (isSelected) {
      const wasDedicated = !primaryDedicatedCleared[channel.name] && effective[0] === imageUrl
      onChannelImagesChange({
        ...channelImages,
        [channel.name]: effective.filter((u) => u !== imageUrl),
      })
      if (wasDedicated) {
        setPrimaryDedicatedCleared((prev) => ({ ...prev, [channel.name]: true }))
      }
    } else {
      const wasCleared = !!primaryDedicatedCleared[channel.name]
      onChannelImagesChange({
        ...channelImages,
        [channel.name]: wasCleared ? [imageUrl, ...effective] : [...effective, imageUrl],
      })
      if (wasCleared) {
        setPrimaryDedicatedCleared((prev) => ({ ...prev, [channel.name]: false }))
      }
    }
  }

  // Shared thumbnail: green border = dedicated, blue = selected/shared-gallery-only, gray = not selected.
  const renderImageThumbnail = ({ key, url, alt, isDedicated, selected, isOnShopify, pickable, onClick, title }) => (
    <div
      key={key}
      onClick={pickable ? onClick : undefined}
      title={title}
      style={{
        cursor: pickable ? 'pointer' : 'default',
        border: isDedicated ? '2px solid #198754' : selected ? '2px solid #0d6efd' : '2px solid #dee2e6',
        borderRadius: '6px',
        padding: '2px',
        position: 'relative',
        width: '56px',
        height: '56px',
        flexShrink: 0,
      }}
    >
      <img
        src={url}
        alt={alt || ''}
        style={{ width: '100%', height: '100%', objectFit: 'cover', borderRadius: '4px' }}
      />
      {selected && (
        <span style={{
          position: 'absolute', top: '2px', right: '2px',
          background: '#0d6efd', borderRadius: '50%',
          width: '14px', height: '14px',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}>
          <i className="bi bi-check text-white" style={{ fontSize: '0.6rem' }} />
        </span>
      )}
      <span style={{
        position: 'absolute', bottom: '2px', right: '2px',
        background: isOnShopify ? '#198754' : '#6c757d',
        borderRadius: '50%',
        width: '12px', height: '12px',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
      }}>
        <i
          className={`bi ${isOnShopify ? 'bi-cloud-check' : 'bi-cloud-slash'} text-white`}
          style={{ fontSize: '0.5rem' }}
        />
      </span>
    </div>
  )

  const getChannelData = (channelName) => {
    const data = selectedChannels[channelName]
    // Handle legacy format (boolean) or new format (object)
    if (typeof data === 'boolean') {
      return { enabled: data, min_price: 0, max_price: 1000 }
    }
    return {
      enabled: data?.enabled || false,
      min_price: data?.min_price ?? 0,
      max_price: data?.max_price ?? 1000,
    }
  }

  const handleChannelToggle = (channelName, checked) => {
    const currentData = getChannelData(channelName)
    onChange({
      ...selectedChannels,
      [channelName]: {
        enabled: checked,
        min_price: currentData.min_price,
        max_price: currentData.max_price,
      },
    })
  }

  const handlePriceChange = (channelName, field, value) => {
    const currentData = getChannelData(channelName)
    onChange({
      ...selectedChannels,
      [channelName]: {
        ...currentData,
        [field]: value === '' ? 0 : parseFloat(value),
      },
    })
  }

  if (!allChannels || allChannels.length === 0) {
    return <p className="text-muted">No channels available</p>
  }

  return (
    <div className="mb-3">
      {allChannels.map(channel => {
        const channelData = getChannelData(channel.name)
        const isEnabled = channelData.enabled

        return (
          <div
            key={channel.id}
            className="border rounded p-2 mb-2"
            style={{ cursor: 'pointer' }}
            onClick={() => handleChannelToggle(channel.name, !isEnabled)}
          >
            <Form.Check
              type="checkbox"
              id={`product-channel-${channel.id}`}
              label={channel.name}
              checked={isEnabled}
              onChange={(e) => {
                e.stopPropagation()
                handleChannelToggle(channel.name, e.target.checked)
              }}
              className={isEnabled ? 'mb-2' : 'mb-0'}
              onClick={(e) => e.stopPropagation()}
            />
            {isEnabled && (
              <>
                <Row className="ms-4" onClick={(e) => e.stopPropagation()}>
                  <Col xs={6}>
                    <Form.Group className="mb-2">
                      <Form.Label className="small text-muted mb-1">Min Price</Form.Label>
                      <Form.Control
                        type="number"
                        size="sm"
                        step="0.01"
                        min="0"
                        value={channelData.min_price}
                        onChange={(e) => handlePriceChange(channel.name, 'min_price', e.target.value)}
                        readOnly={!canEditPrices}
                      />
                    </Form.Group>
                  </Col>
                  <Col xs={6}>
                    <Form.Group className="mb-2">
                      <Form.Label className="small text-muted mb-1">Max Price</Form.Label>
                      <Form.Control
                        type="number"
                        size="sm"
                        step="0.01"
                        min="0"
                        value={channelData.max_price}
                        onChange={(e) => handlePriceChange(channel.name, 'max_price', e.target.value)}
                        readOnly={!canEditPrices}
                      />
                    </Form.Group>
                  </Col>
                </Row>
                {ecommerceImages.length > 0 && typeof onChannelImagesChange === 'function' && !!channel.provider && (
                  <div className="ms-4 mb-2" onClick={(e) => e.stopPropagation()}>
                    {(() => {
                      const langKey = getChannelLangKey(channel)
                      const effectiveUrls = getEffectiveUrls(channel)
                      const hasExplicit = getExplicitUrls(channel.name) != null
                      const selectedCount = effectiveUrls.length
                      const shopifyCount = langKey
                        ? ecommerceImages.filter((img) => !!img.shopify_media_ids?.[langKey]).length
                        : 0

                      return (
                        <>
                          <div className="d-flex align-items-center mb-1 gap-2 flex-wrap">
                            <span className="small fw-semibold">Channel Images</span>
                            {hasExplicit ? (
                              <>
                                <span className="badge bg-warning text-dark" style={{ fontSize: '0.65rem' }}>
                                  {selectedCount} of {ecommerceImages.length} will be pushed
                                </span>
                                <Button
                                  type="button" variant="link" size="sm"
                                  className="p-0 text-danger" style={{ fontSize: '0.75rem' }}
                                  onClick={() => {
                                    onChannelImagesChange({ ...channelImages, [channel.name]: null })
                                    setPrimaryDedicatedCleared((prev) => ({ ...prev, [channel.name]: false }))
                                  }}
                                >
                                  Reset
                                </Button>
                              </>
                            ) : (
                              <span className="badge bg-secondary" style={{ fontSize: '0.65rem' }}>
                                {shopifyCount > 0
                                  ? `${shopifyCount} on Shopify (click to change)`
                                  : 'All images (default)'}
                              </span>
                            )}
                            <span className="ms-auto d-flex gap-2 align-items-center" style={{ fontSize: '0.65rem', color: '#6c757d' }}>
                              <span className="d-flex align-items-center gap-1">
                                <span style={{ background: '#198754', borderRadius: '50%', width: '10px', height: '10px', display: 'inline-block' }} />
                                on Shopify
                              </span>
                              <span className="d-flex align-items-center gap-1">
                                <span style={{ background: '#6c757d', borderRadius: '50%', width: '10px', height: '10px', display: 'inline-block' }} />
                                not pushed
                              </span>
                            </span>
                          </div>
                          <div className="d-flex flex-wrap gap-1">
                            {ecommerceImages.map((image, idx) => {
                              const isOnShopify = langKey && !!image.shopify_media_ids?.[langKey]
                              const selected = effectiveUrls.includes(image.url)
                              const isDedicated = !primaryDedicatedCleared[channel.name]
                                && effectiveUrls[0] === image.url
                              return renderImageThumbnail({
                                key: image.url || idx,
                                url: image.url,
                                alt: image.alt_text || `Image ${idx + 1}`,
                                isDedicated,
                                selected,
                                isOnShopify,
                                pickable: true,
                                onClick: () => handleChannelImageToggle(channel, image.url),
                                title: `${image.alt_text || `Image ${idx + 1}`} — ${isOnShopify ? 'live on Shopify' : 'not on Shopify'}${isDedicated ? ' · dedicated variant image' : selected ? ' · shared gallery only' : ' · will be removed'}`,
                              })
                            })}
                          </div>
                        </>
                      )
                    })()}
                  </div>
                )}
                {productSku && typeof onPushProduct === 'function' && !!channel.provider && (
                  <div className="ms-4 mb-2" onClick={(e) => e.stopPropagation()}>
                    <Button
                      type="button"
                      variant="outline-primary"
                      size="sm"
                      disabled={pushingChannelId != null || pushingAllChannels}
                      onClick={() => onPushProduct(channel)}
                    >
                      {pushingChannelId === channel.id ? (
                        <>
                          <span
                            className="spinner-border spinner-border-sm me-1"
                            role="status"
                            aria-hidden="true"
                          />
                          Pushing…
                        </>
                      ) : (
                        <>
                          <i className="bi bi-cloud-upload me-1" aria-hidden="true" />
                          Push product
                        </>
                      )}
                    </Button>
                  </div>
                )}
                {familyVariants.length > 0 && (
                  <div className="ms-4 mb-2" onClick={(e) => e.stopPropagation()}>
                    <div
                      className="small fw-semibold mb-1 d-flex align-items-center gap-2"
                      style={{ cursor: 'pointer' }}
                      onClick={() => toggleVariantsExpanded(channel.id)}
                    >
                      <i className={`bi bi-chevron-${expandedVariantsChannels[channel.id] ? 'up' : 'down'}`} />
                      Family Variants
                      <span className="badge bg-primary" style={{ fontSize: '0.65rem' }}>
                        {familyVariants.length + 1} pushed together
                      </span>
                    </div>
                    {expandedVariantsChannels[channel.id] && (
                      <>
                        <div className="d-flex flex-column gap-2">
                          {familyVariants.map((variant) => {
                            const images = variantOwnImages[variant.sku]
                            const stillLoading = images === undefined
                            const chosenUrls = variantSelectedImages[variant.sku]
                              ?? (images?.length ? [images[0].url] : [])
                            const variantLangKey = getChannelLangKey(channel)
                            return (
                            <div key={variant.sku} className="border rounded p-2">
                              <div className="d-flex align-items-center gap-2">
                                <span className="variant-checklist-label small fw-semibold">
                                  {variant.value || variant.sku}
                                </span>
                                {!isVariantChannelEnabled(variant, channel.name) && (
                                  <span className="badge bg-secondary" style={{ fontSize: '0.6rem' }}>
                                    channel not enabled on this variant
                                  </span>
                                )}
                              </div>
                              {stillLoading && (
                                <div className="small text-muted mt-1">Loading images…</div>
                              )}
                              {!stillLoading && (!images || images.length === 0) && (
                                <div className="small text-muted mt-1">No images on this product</div>
                              )}
                              {!stillLoading && images?.length > 0 && (
                                <div className="d-flex flex-wrap gap-1 mt-1">
                                  {images.map((image, idx) => {
                                    const url = image.url
                                    const picked = chosenUrls.includes(url)
                                    const isDedicated = chosenUrls[0] === url
                                    const pickable = images.length > 1 && typeof onVariantImageToggle === 'function'
                                    const isOnShopify = variantLangKey && !!image.shopify_media_ids?.[variantLangKey]
                                    let title
                                    if (pickable) {
                                      if (isDedicated) {
                                        title = "this variant's Shopify image — click to remove"
                                      } else if (picked) {
                                        title = 'also pushed to the shared gallery — click to remove'
                                      } else {
                                        title = 'click to also push this image'
                                      }
                                    }
                                    return renderImageThumbnail({
                                      key: url || idx,
                                      url,
                                      alt: '',
                                      isDedicated,
                                      selected: picked,
                                      isOnShopify,
                                      pickable,
                                      onClick: pickable ? () => onVariantImageToggle(variant.sku, url) : undefined,
                                      title,
                                    })
                                  })}
                                </div>
                              )}
                              {typeof onVariantChannelPriceChange === 'function' && (
                                <div className="d-flex align-items-center gap-2 mt-1">
                                  <span className="small text-muted" style={{ minWidth: '28px' }}>Min</span>
                                  <Form.Control
                                    type="number"
                                    size="sm"
                                    step="0.01"
                                    min="0"
                                    style={{ maxWidth: '100px' }}
                                    value={variantOwnChannels[variant.sku]?.[channel.name]?.min_price ?? 0}
                                    onChange={(e) => onVariantChannelPriceChange(channel.name, variant.sku, 'min_price', e.target.value)}
                                  />
                                  <span className="small text-muted" style={{ minWidth: '32px' }}>Max</span>
                                  <Form.Control
                                    type="number"
                                    size="sm"
                                    step="0.01"
                                    min="0"
                                    style={{ maxWidth: '100px' }}
                                    value={variantOwnChannels[variant.sku]?.[channel.name]?.max_price ?? 1000}
                                    onChange={(e) => onVariantChannelPriceChange(channel.name, variant.sku, 'max_price', e.target.value)}
                                  />
                                </div>
                              )}
                            </div>
                            )
                          })}
                        </div>
                        {typeof onPushProductWithVariants === 'function' && (
                          <Button
                            type="button"
                            variant="outline-success"
                            size="sm"
                            className="mt-2"
                            disabled={pushingChannelId != null || pushingAllChannels || pushingVariantsChannelId != null}
                            onClick={() => onPushProductWithVariants(channel)}
                          >
                            {pushingVariantsChannelId === channel.id ? (
                              <>
                                <span
                                  className="spinner-border spinner-border-sm me-1"
                                  role="status"
                                  aria-hidden="true"
                                />
                                Pushing…
                              </>
                            ) : (
                              <>
                                <i className="bi bi-cloud-upload me-1" aria-hidden="true" />
                                Push Family to {channel.name}
                              </>
                            )}
                          </Button>
                        )}
                      </>
                    )}
                  </div>
                )}
              </>
            )}
          </div>
        )
      })}
    </div>
  )
}

export default ProductChannelsSelector
