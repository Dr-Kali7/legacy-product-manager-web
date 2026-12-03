import React, { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react'
import { Form, Row, Col, Button, Badge } from 'react-bootstrap'
import { useApp } from '../../contexts/AppContext'
import apiClient from '../../services/api'

const withCacheBuster = (url) => apiClient.addCacheBuster(url)

const fileToBase64 = (file) => new Promise((resolve, reject) => {
  const reader = new FileReader()
  reader.onload = () => resolve(reader.result)
  reader.onerror = reject
  reader.readAsDataURL(file)
})

// Backend model declares these as float | None — an empty string fails validation
// and silently aborts the whole save, so never send '' for them.
const toFloatOrNull = (v) => {
  if (v === null || v === undefined || v === '') {
    return null
  }
  const n = parseFloat(v)
  return Number.isNaN(n) ? null : n
}

const sanitizeVariantsForSave = (list) => list.map((v) => ({
  ...v,
  stock: parseInt(v.stock, 10) || 0,
  price_override: toFloatOrNull(v.price_override),
  weight: toFloatOrNull(v.weight),
}))

const firstImageUrl = (product) => {
  const imgs = product?.ecommerce_images
  if (!Array.isArray(imgs) || imgs.length === 0) {
    return null
  }
  const first = imgs[0]
  return typeof first === 'string' ? first : first?.url
}

// One Min/Max Price row per channel the target product currently has enabled. `liveChannels`
// is that product's own live `channels` dict (undefined while still loading).
const ChannelPricingEditor = ({ liveChannels, allChannels, onChange }) => {
  if (liveChannels === undefined) {
    return <div className="small text-muted">Loading prices…</div>
  }
  const enabledChannels = (allChannels || []).filter((c) => {
    const data = liveChannels[c.name]
    return typeof data === 'boolean' ? data : !!data?.enabled
  })
  if (enabledChannels.length === 0) {
    return <div className="small text-muted">No active channels</div>
  }
  return (
    <div className="d-flex flex-column gap-2">
      {enabledChannels.map((c) => {
        const data = liveChannels[c.name] || {}
        return (
          <div key={c.id} className="d-flex align-items-center gap-2">
            <span className="small flex-shrink-0" style={{ minWidth: '140px' }}>{c.name}</span>
            <Form.Control
              type="number"
              size="sm"
              step="0.01"
              min="0"
              placeholder="Min"
              value={data.min_price ?? 0}
              onChange={(e) => onChange(c.name, 'min_price', e.target.value)}
            />
            <Form.Control
              type="number"
              size="sm"
              step="0.01"
              min="0"
              placeholder="Max"
              value={data.max_price ?? 1000}
              onChange={(e) => onChange(c.name, 'max_price', e.target.value)}
            />
          </div>
        )
      })}
    </div>
  )
}

// Matches the main product form's 15s autosave cadence (ProductModal.jsx's periodic interval).
const AUTOSAVE_DEBOUNCE_MS = 15000
const SEARCH_DEBOUNCE_MS = 300

// Lower score = closer match. Exact SKU/barcode first, then prefix matches, then substring.
const matchScore = (product, query) => {
  const q = query.toLowerCase()
  const sku = String(product.sku || '').toLowerCase()
  const title = String(product.title || '').toLowerCase()
  const barcodes = (Array.isArray(product.barcode) ? product.barcode : [product.barcode])
    .map((b) => String(b || '').toLowerCase())

  if (sku === q || barcodes.includes(q)) {
    return 0
  }
  if (sku.startsWith(q)) {
    return 1
  }
  if (barcodes.some((b) => b.startsWith(q))) {
    return 2
  }
  if (title.startsWith(q)) {
    return 3
  }
  if (sku.includes(q)) {
    return 4
  }
  if (barcodes.some((b) => b.includes(q))) {
    return 5
  }
  if (title.includes(q)) {
    return 6
  }
  return 7
}

const ProductVariantsSection = forwardRef(function ProductVariantsSection({
  sku,
  productTitle,
  hasVariants,
  onHasVariantsChange,
  variants,
  onVariantsChange,
  onOpenProduct,
  mergedIntoSku,
  mergedIntoTitle,
  onMergedIntoChange,
  onPushAllChannels,
  pushingAllChannels,
  onPushProduct,
  pushingVariantSku,
  allChannels = [],
  markDirty,
  setAutoSaveStatus,
  clearDirty,
}, ref) {
  const { showToast } = useApp()
  const [uploadingIndex, setUploadingIndex] = useState(null)
  const [linkSearchQuery, setLinkSearchQuery] = useState('')
  const [linkSearchResults, setLinkSearchResults] = useState([])
  const [searching, setSearching] = useState(false)
  const [showSearchResults, setShowSearchResults] = useState(false)
  const linkingSkusRef = useRef(new Set())
  const [expandedIndices, setExpandedIndices] = useState(() => new Set())
  const [ownerExpanded, setOwnerExpanded] = useState(false)
  const [resolvedMergedIntoTitle, setResolvedMergedIntoTitle] = useState('')
  // When this product is itself linked into another, we mirror that other product's
  // own editable fields here so it can be viewed/edited/pushed without navigating to it.
  const [primaryPreview, setPrimaryPreview] = useState(null)
  // The `images` cached on a product_variants[] entry is a snapshot from link/connect time —
  // it doesn't update when the variant's own images are edited elsewhere (e.g. the main
  // product's own Images section), so the compact row thumbnail can go stale/blank. Fetched
  // live per SKU here instead, same fix as the per-channel push image picker.
  const [variantLiveImages, setVariantLiveImages] = useState({})
  // Live per-channel {enabled, min_price, max_price} for each connected variant's own product
  // doc — same staleness problem as images, so fetched the same way and reused for the
  // per-channel pricing editor that replaced the old flat Price Override field.
  const [variantLiveChannels, setVariantLiveChannels] = useState({})
  const liveImageFetchRef = useRef({})
  const fileInputRefs = useRef({})
  const ownerFileInputRef = useRef(null)
  const autosaveTimerRef = useRef(null)
  const ownerAutosaveTimerRef = useRef(null)
  const searchDebounceRef = useRef(null)
  const channelPriceTimerRef = useRef({})
  // Holds whatever debounced save hasn't fired yet, so the modal can flush it immediately
  // on close instead of losing it to the 15s wait.
  const pendingFieldSaveRef = useRef(null)
  const pendingOwnerSaveRef = useRef(null)
  const pendingChannelPriceSaveRef = useRef({})

  const isSecondaryView = !hasVariants && !!mergedIntoSku
  const familyPrimarySku = isSecondaryView ? mergedIntoSku : sku
  const familyVariants = isSecondaryView ? (primaryPreview?.variants || []) : variants

  useEffect(() => {
    const skus = familyVariants
      .map((v) => v.sku)
      .filter((s) => s && s !== sku && !liveImageFetchRef.current[s])
    if (skus.length === 0) {
      return
    }
    skus.forEach((s) => { liveImageFetchRef.current[s] = true })
    let cancelled = false
    Promise.all(skus.map((s) => apiClient.getProduct(s).catch(() => null)))
      .then((products) => {
        if (cancelled) return
        setVariantLiveImages((prev) => {
          const next = { ...prev }
          products.forEach((product, idx) => {
            next[skus[idx]] = product ? firstImageUrl(product) : null
          })
          return next
        })
        setVariantLiveChannels((prev) => {
          const next = { ...prev }
          products.forEach((product, idx) => {
            next[skus[idx]] = product?.channels || {}
          })
          return next
        })
      })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [familyVariants.map((v) => v.sku).join(',')])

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

  // Self-heals older breadcrumbs (written before merged_into_title existed) that only have
  // the SKU, and doubles as the fetch that lets a secondary product show the same family view.
  useEffect(() => {
    setResolvedMergedIntoTitle('')
    setPrimaryPreview(null)
    if (!mergedIntoSku) {
      return
    }
    let cancelled = false
    apiClient.getProduct(mergedIntoSku)
      .then((product) => {
        if (cancelled || !product) {
          return
        }
        if (product.title && !mergedIntoTitle) {
          setResolvedMergedIntoTitle(product.title)
        }
        setPrimaryPreview({
          sku: product.sku,
          title: product.title || mergedIntoTitle || mergedIntoSku,
          image: firstImageUrl(product),
          variants: Array.isArray(product.product_variants) ? product.product_variants : [],
          measurement: product.measurement || '',
          weight: product.weight ?? '',
          barcode: Array.isArray(product.barcode) ? (product.barcode[0] || '') : (product.barcode || ''),
          stock: product.stock ?? 0,
          price: product.pa ?? '',
          channels: product.channels || {},
          images: Array.isArray(product.ecommerce_images)
            ? product.ecommerce_images.map((img) => (
                typeof img === 'string' ? { url: img, alt_text: null } : { url: img.url, alt_text: img.alt_text || null }
              )).filter((img) => img.url)
            : [],
        })
      })
      .catch((error) => {
        console.warn(`Failed to fetch primary product ${mergedIntoSku}:`, error)
      })
    return () => { cancelled = true }
  }, [mergedIntoSku, mergedIntoTitle])

  const displayMergedIntoTitle = mergedIntoTitle || resolvedMergedIntoTitle || mergedIntoSku

  const persistFamilyVariants = async (nextVariants) => {
    setAutoSaveStatus && setAutoSaveStatus('saving')
    try {
      await apiClient.updateProduct(familyPrimarySku, {
        has_variants: nextVariants.length > 0,
        product_variants: sanitizeVariantsForSave(nextVariants),
      })
      apiClient.clearCache()
      if (clearDirty) {
        clearDirty()
      }
      if (setAutoSaveStatus) {
        setAutoSaveStatus('saved')
        setTimeout(() => setAutoSaveStatus('idle'), 2000)
      }
    } catch (error) {
      console.error('Failed to save variant change:', error)
      showToast(error.message || 'Failed to save variant change automatically', 'warning')
      // Keep the indicator on "pending" (not "saved") so it's clear the change didn't persist.
      setAutoSaveStatus && setAutoSaveStatus('pending')
    }
  }

  // Maps an owner-panel field to the real product document field. Only the field actually
  // edited gets sent — sending the whole object (as before) would re-push whatever the
  // *other* fields currently hold in local state, clobbering them if that state is stale.
  const OWNER_FIELD_TO_PRODUCT_FIELD = {
    title: 'title',
    measurement: 'measurement',
    weight: 'weight',
    barcode: 'barcode',
    stock: 'stock',
    price: 'pa',
    images: 'ecommerce_images',
  }

  // Persists a single edited field inline to the *other* product this one is linked into —
  // that product owns its own fields directly (it's a full product, not a variant record),
  // so this writes straight to its document instead of into a product_variants entry.
  const persistOwnerField = async (ownerData, field) => {
    const productField = OWNER_FIELD_TO_PRODUCT_FIELD[field]
    if (!ownerData || !productField) {
      return
    }
    let payloadValue
    if (productField === 'weight' || productField === 'pa') {
      payloadValue = toFloatOrNull(ownerData[field])
    } else if (productField === 'barcode') {
      payloadValue = ownerData.barcode ? [ownerData.barcode] : []
    } else if (productField === 'stock') {
      payloadValue = parseInt(ownerData.stock, 10) || 0
    } else if (productField === 'ecommerce_images') {
      payloadValue = ownerData.images
    } else {
      payloadValue = ownerData[field]
    }
    setAutoSaveStatus && setAutoSaveStatus('saving')
    try {
      await apiClient.updateProduct(ownerData.sku, { [productField]: payloadValue })
      apiClient.clearCache()
      if (clearDirty) {
        clearDirty()
      }
      if (setAutoSaveStatus) {
        setAutoSaveStatus('saved')
        setTimeout(() => setAutoSaveStatus('idle'), 2000)
      }
    } catch (error) {
      console.error('Failed to save connected product change:', error)
      showToast(error.message || 'Failed to save connected product change automatically', 'warning')
      setAutoSaveStatus && setAutoSaveStatus('pending')
    }
  }

  const handleOwnerFieldChange = (field, value) => {
    if (markDirty) {
      markDirty()
    }
    const next = { ...primaryPreview, [field]: value }
    setPrimaryPreview(next)
    pendingOwnerSaveRef.current = { next, field }
    clearTimeout(ownerAutosaveTimerRef.current)
    ownerAutosaveTimerRef.current = setTimeout(() => {
      pendingOwnerSaveRef.current = null
      persistOwnerField(next, field)
    }, AUTOSAVE_DEBOUNCE_MS)
  }

  const handleOwnerImageUpload = async (files) => {
    const selected = Array.from(files || [])
    if (selected.length === 0 || !primaryPreview?.sku) {
      return
    }
    try {
      setUploadingIndex('owner')
      const base64Images = await Promise.all(selected.map(fileToBase64))
      const response = await apiClient.uploadProductGalleryImages(primaryPreview.sku, base64Images)
      const uploadedUrls = response?.uploaded_urls || []
      if (uploadedUrls.length > 0) {
        const next = {
          ...primaryPreview,
          images: [...(primaryPreview.images || []), ...uploadedUrls.map((url) => ({ url, alt_text: null }))],
        }
        if (markDirty) {
          markDirty()
        }
        setPrimaryPreview(next)
        await persistOwnerField(next, 'images')
      }
    } catch (error) {
      showToast(error.message || 'Failed to upload image', 'error')
    } finally {
      setUploadingIndex(null)
    }
  }

  const handleOwnerRemoveImage = async (imageUrl) => {
    if (!primaryPreview) {
      return
    }
    const next = { ...primaryPreview, images: (primaryPreview.images || []).filter((img) => img.url !== imageUrl) }
    if (markDirty) {
      markDirty()
    }
    setPrimaryPreview(next)
    await persistOwnerField(next, 'images')
    try {
      await apiClient.deleteProductImages(primaryPreview.sku, [imageUrl])
    } catch (error) {
      console.warn('Failed to delete connected product image from storage:', error)
    }
  }

  // Mirrors handleRemoveVariant, but triggered from the other side of the same connection:
  // removes this product's own entry from the linked product's variant list and clears
  // this product's own breadcrumb, so either side can break the connection.
  const handleDisconnectFromOwner = async () => {
    if (!primaryPreview) {
      return
    }
    if (markDirty) {
      markDirty()
    }
    setAutoSaveStatus && setAutoSaveStatus('saving')
    const updatedVariants = (primaryPreview.variants || []).filter((v) => v.sku !== sku)
    try {
      await apiClient.updateProduct(familyPrimarySku, {
        has_variants: updatedVariants.length > 0,
        product_variants: sanitizeVariantsForSave(updatedVariants),
      })
      await apiClient.updateProduct(sku, { merged_into_sku: null, merged_into_title: null })
      apiClient.clearCache()
      if (clearDirty) {
        clearDirty()
      }
      if (setAutoSaveStatus) {
        setAutoSaveStatus('saved')
        setTimeout(() => setAutoSaveStatus('idle'), 2000)
      }
      if (onMergedIntoChange) {
        onMergedIntoChange(null, null)
      }
    } catch (error) {
      console.error('Failed to disconnect from linked product:', error)
      showToast(error.message || 'Failed to disconnect', 'error')
      setAutoSaveStatus && setAutoSaveStatus('pending')
    }
  }

  const applyFamilyVariantsChange = (nextVariants) => {
    if (markDirty) {
      markDirty()
    }
    if (isSecondaryView) {
      setPrimaryPreview((prev) => (prev ? { ...prev, variants: nextVariants } : prev))
    } else {
      onVariantsChange(nextVariants)
      onHasVariantsChange(nextVariants.length > 0)
    }
  }

  // Live search-as-you-type across SKU, title, and barcode, ranked by closeness of match.
  useEffect(() => {
    const query = linkSearchQuery.trim()
    if (!query) {
      setLinkSearchResults([])
      setSearching(false)
      return
    }
    setSearching(true)
    clearTimeout(searchDebounceRef.current)
    searchDebounceRef.current = setTimeout(async () => {
      try {
        const response = await apiClient.getProducts({ search: query, page: 1, per_page: 20 })
        const candidates = (response?.products || []).filter((p) => (
          // Family/mesh host rows collapse a whole group into one synthetic-SKU result (e.g.
          // "family-mesh-test123456demo") whose sku never matches any real member sku below, so
          // it slips past the already-added check and offers an unlinkable fake candidate. Same
          // guard as ProductFamilyModal.jsx's add-variant search.
          !p.is_family
          && !String(p.sku || '').startsWith('family-')
          && p.sku !== familyPrimarySku
          && !familyVariants.some((v) => v.sku === p.sku)
        ))
        candidates.sort((a, b) => matchScore(a, query) - matchScore(b, query))
        setLinkSearchResults(candidates.slice(0, 8))
      } catch (error) {
        console.warn('Product search failed:', error)
        setLinkSearchResults([])
      } finally {
        setSearching(false)
      }
    }, SEARCH_DEBOUNCE_MS)
    return () => clearTimeout(searchDebounceRef.current)
  }, [linkSearchQuery, familyPrimarySku, familyVariants])

  const buildVariantEntry = (p) => ({
    sku: p.sku,
    value: p.title || p.measurement || '',
    measurement: p.measurement || '',
    weight: p.weight || '',
    barcode: Array.isArray(p.barcode) ? (p.barcode[0] || '') : (p.barcode || ''),
    stock: p.stock || 0,
    price_override: p.pa || '',
    images: Array.isArray(p.ecommerce_images)
      ? p.ecommerce_images.map((img) => (
          typeof img === 'string' ? { url: img, alt_text: null } : { url: img.url, alt_text: img.alt_text || null }
        )).filter((img) => img.url)
      : [],
    source_sku: p.sku,
  })

  // Full mesh, not single-owner: when a new member joins, EVERY existing member (plus the
  // new one) gets its own has_variants=true + product_variants listing every other member —
  // not just the page you happened to link from. Otherwise a product linked from page A never
  // shows up when opening page B, even though they're now the same family (the exact bug
  // Kali hit: test123456demo was only visible from the two pages it was linked from).
  // Every member is re-fetched fresh and every write fires in parallel (not one at a time), so
  // the whole family is consistent again before this function returns — not gradually.
  // Optimistic: the row appears the instant you click a search result (built from the search
  // result's own fields), while the fetch-every-member + write-every-member round trips that
  // make the mesh consistent happen in the background. Reconciled with the authoritative
  // buildVariantEntry() once those settle, or rolled back to previousVariants on failure.
  const linkProduct = (otherProduct) => {
    if (
      otherProduct.sku === familyPrimarySku
      || familyVariants.some((v) => v.sku === otherProduct.sku)
      || linkingSkusRef.current.has(otherProduct.sku)
    ) {
      showToast('This product is already added as a variant', 'warning')
      return
    }

    linkingSkusRef.current.add(otherProduct.sku)
    const previousVariants = familyVariants
    applyFamilyVariantsChange([...previousVariants, buildVariantEntry(otherProduct)])
    setLinkSearchQuery('')
    setLinkSearchResults([])
    setShowSearchResults(false)
    if (setAutoSaveStatus) {
      setAutoSaveStatus('saving')
    }

    ;(async () => {
      try {
        const allMemberSkus = [familyPrimarySku, ...previousVariants.map((v) => v.sku), otherProduct.sku]

        const freshProducts = await Promise.all(
          allMemberSkus.map((sku) => (
            sku === otherProduct.sku
              ? Promise.resolve(otherProduct)
              : apiClient.getProduct(sku).catch(() => null)
          ))
        )
        const bySku = {}
        freshProducts.forEach((p, idx) => {
          if (p) bySku[allMemberSkus[idx]] = p
        })
        const validSkus = allMemberSkus.filter((sku) => bySku[sku])

        await Promise.all(
          validSkus.map((memberSku) => {
            const siblingEntries = validSkus
              .filter((s) => s !== memberSku)
              .map((s) => buildVariantEntry(bySku[s]))
            return apiClient.updateProduct(memberSku, {
              has_variants: true,
              product_variants: sanitizeVariantsForSave(siblingEntries),
            })
          })
        )
        apiClient.clearCache()

        const updatedVariants = validSkus
          .filter((s) => s !== familyPrimarySku)
          .map((s) => buildVariantEntry(bySku[s]))
        applyFamilyVariantsChange(updatedVariants)
        if (setAutoSaveStatus) {
          setAutoSaveStatus('saved')
          setTimeout(() => setAutoSaveStatus('idle'), 2000)
        }
      } catch (error) {
        showToast(error.message || `Failed to link ${otherProduct.sku}`, 'error')
        applyFamilyVariantsChange(previousVariants)
        if (setAutoSaveStatus) {
          setAutoSaveStatus('pending')
        }
      } finally {
        linkingSkusRef.current.delete(otherProduct.sku)
      }
    })()
  }

  // Mirror of linkProduct: removing a member has to clear it everywhere, not just from the
  // page you removed it on — every remaining member's array drops it, AND the removed
  // member's own doc gets has_variants/product_variants/merged_into_sku all cleared, so it
  // genuinely stops claiming to be part of any family (the bug Kali hit: a removed member
  // kept showing "Part of the same family as X" because only the local array was touched).
  const handleRemoveVariant = async (index) => {
    const removedSku = familyVariants[index]?.sku
    const updatedVariants = familyVariants.filter((_, i) => i !== index)
    applyFamilyVariantsChange(updatedVariants)

    try {
      const remainingMemberSkus = [familyPrimarySku, ...updatedVariants.map((v) => v.sku)]
      const primaryFresh = familyPrimarySku
        ? await apiClient.getProduct(familyPrimarySku).catch(() => null)
        : null
      const entryBySku = {}
      if (primaryFresh) entryBySku[familyPrimarySku] = buildVariantEntry(primaryFresh)
      updatedVariants.forEach((v) => { entryBySku[v.sku] = v })
      const validMemberSkus = remainingMemberSkus.filter((s) => entryBySku[s])

      await Promise.all([
        ...validMemberSkus.map((memberSku) => {
          const siblingEntries = validMemberSkus
            .filter((s) => s !== memberSku)
            .map((s) => entryBySku[s])
          return apiClient.updateProduct(memberSku, {
            has_variants: siblingEntries.length > 0,
            product_variants: sanitizeVariantsForSave(siblingEntries),
          })
        }),
        removedSku
          ? apiClient.updateProduct(removedSku, {
              has_variants: false,
              product_variants: [],
              merged_into_sku: null,
              merged_into_title: null,
            }).catch((err) => console.warn(`Failed to clear removed member ${removedSku}:`, err))
          : Promise.resolve(),
      ])
      apiClient.clearCache()
    } catch (error) {
      console.error('Failed to remove variant from all members:', error)
      showToast(error.message || 'Failed to remove variant', 'warning')
    }
  }

  // Maps a variant sub-record field to the linked product's own document field. Only the
  // field actually edited gets sent — sending the whole record would re-push whatever the
  // *other* fields currently hold in local state, clobbering them if that state is stale
  // (e.g. a value from before a recent unrelated edit hasn't been re-fetched yet).
  const VARIANT_TO_PRODUCT_FIELD = {
    value: 'title',
    measurement: 'measurement',
    weight: 'weight',
    barcode: 'barcode',
    stock: 'stock',
    price_override: 'pa',
  }

  const persistVariantOwnField = async (variant, field) => {
    const targetSku = variant.source_sku || variant.sku
    const productField = VARIANT_TO_PRODUCT_FIELD[field]
    if (!targetSku || !productField) {
      return
    }
    let payloadValue
    if (productField === 'weight' || productField === 'pa') {
      payloadValue = toFloatOrNull(variant[field])
    } else if (productField === 'barcode') {
      payloadValue = variant.barcode ? [variant.barcode] : []
    } else if (productField === 'stock') {
      payloadValue = parseInt(variant.stock, 10) || 0
    } else {
      payloadValue = variant[field] || null
    }
    try {
      await apiClient.updateProduct(targetSku, { [productField]: payloadValue })
      apiClient.clearCache()
    } catch (error) {
      console.warn(`Failed to sync ${field} back to linked product ${targetSku}:`, error)
    }
  }

  // Sends only the one channel's full {enabled, min_price, max_price} object — the backend
  // merges `channels` one key deep (per channel name), so a partial sub-object here would
  // wipe that channel's `enabled`/other price field instead of just updating what changed.
  const persistChannelPrice = async (targetSku, channelName, updatedChannelData) => {
    try {
      await apiClient.updateProduct(targetSku, { channels: { [channelName]: updatedChannelData } })
      apiClient.clearCache()
    } catch (error) {
      console.warn(`Failed to save ${channelName} price for ${targetSku}:`, error)
      showToast(`Failed to save price for ${targetSku}`, 'warning')
    }
  }

  // Default `enabled: false` when nothing was loaded yet — editing a price must never be what
  // silently turns a channel on for a variant.
  const handleVariantChannelPriceChange = (variantSku, channelName, field, value) => {
    const key = `variant:${variantSku}:${channelName}`
    const current = variantLiveChannels[variantSku]?.[channelName] || { enabled: false, min_price: 0, max_price: 1000 }
    const updated = { ...current, [field]: value === '' ? 0 : parseFloat(value) }
    setVariantLiveChannels((prev) => ({
      ...prev,
      [variantSku]: { ...(prev[variantSku] || {}), [channelName]: updated },
    }))
    if (markDirty) {
      markDirty()
    }
    pendingChannelPriceSaveRef.current[key] = { targetSku: variantSku, channelName, updated }
    clearTimeout(channelPriceTimerRef.current[key])
    channelPriceTimerRef.current[key] = setTimeout(() => {
      delete pendingChannelPriceSaveRef.current[key]
      persistChannelPrice(variantSku, channelName, updated)
    }, AUTOSAVE_DEBOUNCE_MS)
  }

  const handleOwnerChannelPriceChange = (channelName, field, value) => {
    const ownerSku = primaryPreview?.sku
    if (!ownerSku) {
      return
    }
    const key = `owner:${ownerSku}:${channelName}`
    const current = primaryPreview?.channels?.[channelName] || { enabled: false, min_price: 0, max_price: 1000 }
    const updated = { ...current, [field]: value === '' ? 0 : parseFloat(value) }
    setPrimaryPreview((prev) => (prev ? { ...prev, channels: { ...(prev.channels || {}), [channelName]: updated } } : prev))
    if (markDirty) {
      markDirty()
    }
    pendingChannelPriceSaveRef.current[key] = { targetSku: ownerSku, channelName, updated }
    clearTimeout(channelPriceTimerRef.current[key])
    channelPriceTimerRef.current[key] = setTimeout(() => {
      delete pendingChannelPriceSaveRef.current[key]
      persistChannelPrice(ownerSku, channelName, updated)
    }, AUTOSAVE_DEBOUNCE_MS)
  }

  const handleFieldChange = (index, field, value) => {
    const updatedVariants = familyVariants.map((variant, i) => (
      i === index ? { ...variant, [field]: value } : variant
    ))
    applyFamilyVariantsChange(updatedVariants)

    // Debounced autosave so we don't fire a request on every keystroke. The pending payload
    // is also stashed in a ref so the modal can flush it immediately if closed before it fires.
    pendingFieldSaveRef.current = { updatedVariants, index, field }
    clearTimeout(autosaveTimerRef.current)
    autosaveTimerRef.current = setTimeout(() => {
      pendingFieldSaveRef.current = null
      persistFamilyVariants(updatedVariants)
      persistVariantOwnField(updatedVariants[index], field)
    }, AUTOSAVE_DEBOUNCE_MS)
  }

  const handleImageUpload = async (index, files) => {
    const selected = Array.from(files || [])
    const uploadSku = familyVariants[index]?.sku
    if (selected.length === 0 || !uploadSku) {
      return
    }
    try {
      setUploadingIndex(index)
      const base64Images = await Promise.all(selected.map(fileToBase64))
      const response = await apiClient.uploadProductGalleryImages(uploadSku, base64Images)
      const uploadedUrls = response?.uploaded_urls || []
      if (uploadedUrls.length > 0) {
        const nextImages = [
          ...(familyVariants[index].images || []),
          ...uploadedUrls.map((url) => ({ url, alt_text: null })),
        ]
        const updatedVariants = familyVariants.map((variant, i) => (
          i === index ? { ...variant, images: nextImages } : variant
        ))
        applyFamilyVariantsChange(updatedVariants)
        await persistFamilyVariants(updatedVariants)
      }
    } catch (error) {
      showToast(error.message || 'Failed to upload variant image', 'error')
    } finally {
      setUploadingIndex(null)
    }
  }

  const handleRemoveImage = async (index, imageUrl) => {
    const nextImages = (familyVariants[index].images || []).filter((img) => img.url !== imageUrl)
    const updatedVariants = familyVariants.map((variant, i) => (
      i === index ? { ...variant, images: nextImages } : variant
    ))
    applyFamilyVariantsChange(updatedVariants)
    await persistFamilyVariants(updatedVariants)
    try {
      await apiClient.deleteProductImages(familyVariants[index].sku, [imageUrl])
    } catch (error) {
      console.warn('Failed to delete variant image from storage:', error)
    }
  }

  const canManage = isSecondaryView ? !!primaryPreview : true

  // Lets the modal flush any pending debounced variant/owner-panel save immediately when
  // it's about to close (X button, footer Close button, or clicking outside) — otherwise a
  // 15s-old edit could be lost since the modal unmounts before the debounce ever fires.
  useImperativeHandle(ref, () => ({
    flush: () => {
      if (pendingFieldSaveRef.current) {
        const { updatedVariants, index, field } = pendingFieldSaveRef.current
        pendingFieldSaveRef.current = null
        clearTimeout(autosaveTimerRef.current)
        persistFamilyVariants(updatedVariants)
        persistVariantOwnField(updatedVariants[index], field)
      }
      if (pendingOwnerSaveRef.current) {
        const { next, field } = pendingOwnerSaveRef.current
        pendingOwnerSaveRef.current = null
        clearTimeout(ownerAutosaveTimerRef.current)
        persistOwnerField(next, field)
      }
      const pendingChannelSaves = Object.entries(pendingChannelPriceSaveRef.current)
      pendingChannelPriceSaveRef.current = {}
      pendingChannelSaves.forEach(([key, { targetSku, channelName, updated }]) => {
        clearTimeout(channelPriceTimerRef.current[key])
        persistChannelPrice(targetSku, channelName, updated)
      })
    },
  }))

  return (
    <>
      <div className="modal-section-header">Variants</div>

      {/* Only for genuine breadcrumb-only secondaries (no own mesh) — a full mesh member
          (has_variants=true) is a peer, not "part of" any one other member, even if it still
          carries a stale merged_into_sku from before it had its own product_variants. */}
      {isSecondaryView && (
        <div className="mb-2">
          <span
            className="text-muted"
            role="button"
            style={{ cursor: 'pointer' }}
            onClick={() => onOpenProduct && onOpenProduct(mergedIntoSku)}
            title={`Open ${displayMergedIntoTitle}`}
          >
            <i className="bi bi-link-45deg me-1"></i>
            Part of the same family as <strong>{displayMergedIntoTitle}</strong>
          </span>
        </div>
      )}

      <div className="d-flex flex-wrap gap-2 mb-3">
        {!hasVariants && !mergedIntoSku && (
          <Button
            type="button"
            variant="outline-primary"
            size="sm"
            onClick={() => onHasVariantsChange(true)}
          >
            <i className="bi bi-plus-lg me-1"></i> Add Variant
          </Button>
        )}
        {(hasVariants || isSecondaryView) && onPushAllChannels && (
          <Button
            type="button"
            variant="outline-success"
            size="sm"
            disabled={pushingAllChannels}
            onClick={onPushAllChannels}
            title="Push this product to all of its active channels"
          >
            <i className="bi bi-cloud-arrow-up me-1"></i>
            {pushingAllChannels ? 'Pushing...' : 'Push to All Active Channels'}
          </Button>
        )}
      </div>

      {canManage && (hasVariants || isSecondaryView) && (
        <>

          <div className="d-flex flex-column gap-2">
            {isSecondaryView && primaryPreview && (
              <div className="border rounded">
                <div
                  className="d-flex align-items-center gap-2 p-2"
                  style={{ cursor: 'pointer' }}
                  onClick={() => setOwnerExpanded((prev) => !prev)}
                >
                  {primaryPreview.image ? (
                    <img
                      src={withCacheBuster(primaryPreview.image)}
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
                    title={`Open ${primaryPreview.title}`}
                    onClick={(e) => {
                      e.stopPropagation()
                      onOpenProduct && onOpenProduct(primaryPreview.sku)
                    }}
                  >
                    {primaryPreview.title}
                  </span>
                  <div className="flex-grow-1" style={{ minWidth: 0 }} />
                  {primaryPreview.measurement && (
                    <Badge bg="secondary" className="flex-shrink-0">{primaryPreview.measurement}</Badge>
                  )}
                  {primaryPreview.weight ? (
                    <Badge bg="secondary" className="flex-shrink-0">{primaryPreview.weight}g</Badge>
                  ) : null}
                  <i className={`bi bi-chevron-${ownerExpanded ? 'up' : 'down'} flex-shrink-0 text-muted`}></i>
                  {onPushProduct && (
                    <Button
                      type="button"
                      variant="link"
                      size="sm"
                      className="flex-shrink-0 p-0 text-success"
                      disabled={pushingVariantSku === primaryPreview.sku}
                      onClick={(e) => {
                        e.stopPropagation()
                        onPushProduct(primaryPreview.sku)
                      }}
                      title="Push to all active channels"
                    >
                      <i className="bi bi-cloud-arrow-up"></i>
                    </Button>
                  )}
                  <Button
                    type="button"
                    variant="link"
                    size="sm"
                    className="flex-shrink-0 p-0 text-danger"
                    onClick={(e) => {
                      e.stopPropagation()
                      handleDisconnectFromOwner()
                    }}
                    title="Disconnect"
                  >
                    <i className="bi bi-trash"></i>
                  </Button>
                </div>

                {ownerExpanded && (
                  <div className="p-3 border-top" onClick={(e) => e.stopPropagation()}>
                    <Row>
                      <Col md={3}>
                        <Form.Group className="mb-2">
                          <Form.Label>Value</Form.Label>
                          <Form.Control
                            type="text"
                            placeholder="e.g. 50ml"
                            value={primaryPreview.title ?? ''}
                            onChange={(e) => handleOwnerFieldChange('title', e.target.value)}
                          />
                        </Form.Group>
                      </Col>
                      <Col md={3}>
                        <Form.Group className="mb-2">
                          <Form.Label>Barcode</Form.Label>
                          <Form.Control
                            type="text"
                            value={primaryPreview.barcode ?? ''}
                            onChange={(e) => handleOwnerFieldChange('barcode', e.target.value)}
                          />
                        </Form.Group>
                      </Col>
                      <Col md={3}>
                        <Form.Group className="mb-2">
                          <Form.Label>Stock</Form.Label>
                          <Form.Control
                            type="number"
                            min="0"
                            value={primaryPreview.stock ?? 0}
                            onChange={(e) => handleOwnerFieldChange('stock', e.target.value)}
                          />
                        </Form.Group>
                      </Col>
                      <Col md={3}>
                        <Form.Group className="mb-2">
                          <Form.Label>Volume/Measurement</Form.Label>
                          <Form.Control
                            type="text"
                            placeholder="e.g. 50ml"
                            value={primaryPreview.measurement ?? ''}
                            onChange={(e) => handleOwnerFieldChange('measurement', e.target.value)}
                          />
                        </Form.Group>
                      </Col>
                    </Row>
                    <Row>
                      <Col md={3}>
                        <Form.Group className="mb-2">
                          <Form.Label>Weight (g)</Form.Label>
                          <Form.Control
                            type="number"
                            step="0.01"
                            min="0"
                            value={primaryPreview.weight ?? ''}
                            onChange={(e) => handleOwnerFieldChange('weight', e.target.value)}
                          />
                        </Form.Group>
                      </Col>
                    </Row>
                    <Form.Group className="mb-2">
                      <Form.Label>Pricing per channel</Form.Label>
                      <ChannelPricingEditor
                        liveChannels={primaryPreview.channels}
                        allChannels={allChannels}
                        onChange={handleOwnerChannelPriceChange}
                      />
                    </Form.Group>
                    <Form.Group className="mb-2">
                      <Form.Label>Images</Form.Label>
                      <div className="d-flex flex-wrap gap-2 align-items-center">
                        {(primaryPreview.images || []).map((img) => (
                          <div key={img.url} style={{ position: 'relative' }}>
                            <img
                              src={withCacheBuster(img.url)}
                              alt=""
                              style={{ width: '70px', height: '70px', objectFit: 'cover', borderRadius: '4px' }}
                            />
                            <Button
                              variant="danger"
                              size="sm"
                              style={{ position: 'absolute', top: 0, right: 0, padding: '0 4px' }}
                              onClick={() => handleOwnerRemoveImage(img.url)}
                            >
                              <i className="bi bi-x"></i>
                            </Button>
                          </div>
                        ))}
                        <Button
                          type="button"
                          variant="outline-primary"
                          size="sm"
                          disabled={uploadingIndex === 'owner'}
                          onClick={() => ownerFileInputRef.current?.click()}
                        >
                          {uploadingIndex === 'owner' ? 'Uploading...' : (
                            <><i className="bi bi-upload me-1"></i> Upload</>
                          )}
                        </Button>
                        <input
                          ref={ownerFileInputRef}
                          type="file"
                          accept="image/*"
                          multiple
                          style={{ display: 'none' }}
                          onChange={(e) => {
                            handleOwnerImageUpload(e.target.files)
                            e.target.value = ''
                          }}
                        />
                      </div>
                    </Form.Group>
                  </div>
                )}
              </div>
            )}

            {familyVariants.map((variant, index) => {
              if (isSecondaryView && variant.sku === sku) {
                return null
              }
              const isExpanded = expandedIndices.has(index)
              const liveImage = variantLiveImages[variant.sku]
              const thumbnailUrl = liveImage !== undefined ? liveImage : (variant.images || [])[0]?.url

              return (
                <div key={index} className="border rounded">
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
                      title={`Open ${variant.value || variant.sku}`}
                      onClick={(e) => {
                        e.stopPropagation()
                        onOpenProduct && onOpenProduct(variant.source_sku || variant.sku)
                      }}
                    >
                      {variant.value || <span className="text-muted">Untitled variant</span>}
                    </span>
                    <div className="flex-grow-1" style={{ minWidth: 0 }} />
                    {variant.measurement && (
                      <Badge bg="secondary" className="flex-shrink-0">{variant.measurement}</Badge>
                    )}
                    {variant.weight && (
                      <Badge bg="secondary" className="flex-shrink-0">{variant.weight}g</Badge>
                    )}
                    <i className={`bi bi-chevron-${isExpanded ? 'up' : 'down'} flex-shrink-0 text-muted`}></i>
                    {onPushProduct && (
                      <Button
                        type="button"
                        variant="link"
                        size="sm"
                        className="flex-shrink-0 p-0 text-success"
                        disabled={pushingVariantSku === (variant.source_sku || variant.sku)}
                        onClick={(e) => {
                          e.stopPropagation()
                          onPushProduct(variant.source_sku || variant.sku)
                        }}
                        title="Push to all active channels"
                      >
                        <i className="bi bi-cloud-arrow-up"></i>
                      </Button>
                    )}
                    <Button
                      type="button"
                      variant="link"
                      size="sm"
                      className="flex-shrink-0 p-0 text-danger"
                      onClick={(e) => {
                        e.stopPropagation()
                        handleRemoveVariant(index)
                      }}
                      title="Remove"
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
                              value={variant.value}
                              onChange={(e) => handleFieldChange(index, 'value', e.target.value)}
                            />
                          </Form.Group>
                        </Col>
                        <Col md={3}>
                          <Form.Group className="mb-2">
                            <Form.Label>SKU</Form.Label>
                            <Form.Control
                              type="text"
                              value={variant.sku}
                              onChange={(e) => handleFieldChange(index, 'sku', e.target.value)}
                            />
                          </Form.Group>
                        </Col>
                        <Col md={3}>
                          <Form.Group className="mb-2">
                            <Form.Label>Barcode</Form.Label>
                            <Form.Control
                              type="text"
                              value={variant.barcode ?? ''}
                              onChange={(e) => handleFieldChange(index, 'barcode', e.target.value)}
                            />
                          </Form.Group>
                        </Col>
                        <Col md={3}>
                          <Form.Group className="mb-2">
                            <Form.Label>Stock</Form.Label>
                            <Form.Control
                              type="number"
                              min="0"
                              value={variant.stock}
                              onChange={(e) => handleFieldChange(index, 'stock', e.target.value)}
                            />
                          </Form.Group>
                        </Col>
                      </Row>
                      <Row>
                        <Col md={3}>
                          <Form.Group className="mb-2">
                            <Form.Label>Volume/Measurement</Form.Label>
                            <Form.Control
                              type="text"
                              placeholder="e.g. 50ml"
                              value={variant.measurement ?? ''}
                              onChange={(e) => handleFieldChange(index, 'measurement', e.target.value)}
                            />
                          </Form.Group>
                        </Col>
                        <Col md={3}>
                          <Form.Group className="mb-2">
                            <Form.Label>Weight (g)</Form.Label>
                            <Form.Control
                              type="number"
                              step="0.01"
                              min="0"
                              value={variant.weight ?? ''}
                              onChange={(e) => handleFieldChange(index, 'weight', e.target.value)}
                            />
                          </Form.Group>
                        </Col>
                      </Row>
                      <Form.Group className="mb-2">
                        <Form.Label>Pricing per channel</Form.Label>
                        <ChannelPricingEditor
                          liveChannels={variantLiveChannels[variant.sku]}
                          allChannels={allChannels}
                          onChange={(channelName, field, value) => (
                            handleVariantChannelPriceChange(variant.source_sku || variant.sku, channelName, field, value)
                          )}
                        />
                      </Form.Group>
                      <Form.Group className="mb-2">
                        <Form.Label>Images</Form.Label>
                        <div className="d-flex flex-wrap gap-2 align-items-center">
                          {(variant.images || []).map((img) => (
                            <div key={img.url} style={{ position: 'relative' }}>
                              <img
                                src={withCacheBuster(img.url)}
                                alt=""
                                style={{ width: '70px', height: '70px', objectFit: 'cover', borderRadius: '4px' }}
                              />
                              <Button
                                variant="danger"
                                size="sm"
                                style={{ position: 'absolute', top: 0, right: 0, padding: '0 4px' }}
                                onClick={() => handleRemoveImage(index, img.url)}
                              >
                                <i className="bi bi-x"></i>
                              </Button>
                            </div>
                          ))}
                          <Button
                            type="button"
                            variant="outline-primary"
                            size="sm"
                            disabled={uploadingIndex === index}
                            onClick={() => fileInputRefs.current[index]?.click()}
                          >
                            {uploadingIndex === index ? 'Uploading...' : (
                              <><i className="bi bi-upload me-1"></i> Upload</>
                            )}
                          </Button>
                          <input
                            ref={(el) => { fileInputRefs.current[index] = el }}
                            type="file"
                            accept="image/*"
                            multiple
                            style={{ display: 'none' }}
                            onChange={(e) => {
                              handleImageUpload(index, e.target.files)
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

          <div className="mt-2" style={{ position: 'relative', maxWidth: '420px' }}>
            <Form.Control
              type="text"
              size="sm"
              placeholder="Search by SKU, title, or barcode to add a variant..."
              value={linkSearchQuery}
              onChange={(e) => {
                setLinkSearchQuery(e.target.value)
                setShowSearchResults(true)
              }}
              onFocus={() => setShowSearchResults(true)}
              onBlur={() => setTimeout(() => setShowSearchResults(false), 150)}
            />
            {showSearchResults && linkSearchQuery.trim() && (
              <div
                className="border rounded shadow-sm bg-body"
                style={{
                  position: 'absolute',
                  top: '100%',
                  left: 0,
                  right: 0,
                  zIndex: 20,
                  maxHeight: '280px',
                  overflowY: 'auto',
                }}
              >
                {searching && (
                  <div className="p-2 text-muted small">Searching...</div>
                )}
                {!searching && linkSearchResults.length === 0 && (
                  <div className="p-2 text-muted small">No matching products found</div>
                )}
                {!searching && linkSearchResults.map((product) => {
                  const thumb = firstImageUrl(product)
                  const barcodeDisplay = Array.isArray(product.barcode)
                    ? product.barcode[0]
                    : product.barcode
                  return (
                    <div
                      key={product.sku}
                      className="d-flex align-items-center gap-2 p-2 border-bottom"
                      style={{ cursor: 'pointer' }}
                      onMouseDown={(e) => {
                        e.preventDefault()
                        linkProduct(product)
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
                        <div className="small text-muted text-truncate">
                          {product.sku}{barcodeDisplay ? ` · ${barcodeDisplay}` : ''}
                        </div>
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </>
      )}
    </>
  )
})

export default ProductVariantsSection
