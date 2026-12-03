import React, { useState, useEffect, useRef } from 'react'
import { Modal, Button, Form, Row, Col, Badge, Alert, Dropdown, ButtonGroup, Spinner } from 'react-bootstrap'
import apiClient from '../../services/api'
import { useApp } from '../../contexts/AppContext'
import { useAuth } from '../../contexts/AuthContext'
import { useSettings } from '../../contexts/SettingsContext'
import BarcodeManagementModal from '../modals/BarcodeManagementModal'
import MetafieldsManagementModal from '../modals/MetafieldsManagementModal'
import CategoryManagementModal from '../modals/CategoryManagementModal'
import EcommerceImagesModal from '../modals/EcommerceImagesModal'
import ShopifyInfoModal from '../modals/ShopifyInfoModal'
import ProductImageUpload from './ProductImageUpload'
import ProductVariantsSection from './ProductVariantsSection'
import ProductChannelsSelector, { getChannelLangKey } from './ProductChannelsSelector'
import { normalizeProductMetafieldsMap } from '../../utils/productMetafields'

/** Locale code → flag emoji (GB for English). Extend as new stores/locales are added. */
const LANGUAGE_FLAG_EMOJI = {
  en: '🇬🇧',
  'en-gb': '🇬🇧',
  'en-us': '🇺🇸',
  fr: '🇫🇷',
  de: '🇩🇪',
  nl: '🇳🇱',
  es: '🇪🇸',
  it: '🇮🇹',
  pt: '🇵🇹',
  pl: '🇵🇱',
  be: '🇧🇪',
  at: '🇦🇹',
  ch: '🇨🇭',
  ie: '🇮🇪',
  uk: '🇬🇧',
  us: '🇺🇸',
  ca: '🇨🇦',
  au: '🇦🇺',
  nz: '🇳🇿',
  jp: '🇯🇵',
  cn: '🇨🇳',
  se: '🇸🇪',
  no: '🇳🇴',
  dk: '🇩🇰',
  fi: '🇫🇮',
}

const languageCodeToFlagEmoji = (lang) => {
  if (!lang || typeof lang !== 'string') {
    return '🌐'
  }
  const key = lang.toLowerCase().trim()
  if (LANGUAGE_FLAG_EMOJI[key]) {
    return LANGUAGE_FLAG_EMOJI[key]
  }
  const base = key.split(/[-_]/)[0]
  return LANGUAGE_FLAG_EMOJI[base] || '🌐'
}

const MOCK_AI_SYSTEM_INSTRUCTION = 'Optimize for e-commerce visual quality with a clean background, professional lighting, accurate colors, and a marketplace-ready presentation.'
const AI_JOBS_CACHE_TTL_MS = 180000
const aiJobsMemoryCache = new Map()

const getAiJobsCacheKey = (productKey) => `aiJobs:${productKey || 'unknown'}`

const readAiJobsCache = (productKey) => {
  if (!productKey) {
    return null
  }

  const cacheKey = getAiJobsCacheKey(productKey)
  const now = Date.now()
  const memoryEntry = aiJobsMemoryCache.get(cacheKey)
  if (memoryEntry && now - memoryEntry.timestamp <= AI_JOBS_CACHE_TTL_MS) {
    return memoryEntry
  }

  try {
    const raw = window.sessionStorage.getItem(cacheKey)
    if (!raw) {
      return null
    }
    const parsed = JSON.parse(raw)
    if (!parsed?.timestamp || !Array.isArray(parsed?.jobs)) {
      return null
    }
    if (now - parsed.timestamp > AI_JOBS_CACHE_TTL_MS) {
      window.sessionStorage.removeItem(cacheKey)
      return null
    }
    aiJobsMemoryCache.set(cacheKey, parsed)
    return parsed
  } catch (error) {
    console.error('Failed to read AI jobs cache:', error)
    return null
  }
}

const writeAiJobsCache = (productKey, jobs) => {
  if (!productKey) {
    return
  }

  const cacheKey = getAiJobsCacheKey(productKey)
  const payload = {
    timestamp: Date.now(),
    jobs,
  }
  aiJobsMemoryCache.set(cacheKey, payload)
  try {
    window.sessionStorage.setItem(cacheKey, JSON.stringify(payload))
  } catch (error) {
    console.error('Failed to write AI jobs cache:', error)
  }
}

const clearAiJobsCache = (productKey) => {
  if (!productKey) {
    return
  }

  const cacheKey = getAiJobsCacheKey(productKey)
  aiJobsMemoryCache.delete(cacheKey)
  try {
    window.sessionStorage.removeItem(cacheKey)
  } catch (error) {
    console.error('Failed to clear AI jobs cache:', error)
  }
}

// Warnings that list SKUs (e.g. "already exists as a separate Shopify product") need enough
// time on screen to actually read and copy them, not the default 5s toast.
const SKU_WARNING_TOAST_MS = 20000

function ProductModal({ show, onHide, product, onSave, onNavigateToProduct, onBackToFamily }) {
  const { showToast, showLoading, hideLoading } = useApp()
  const { hasPermission } = useAuth()
  const { preferences, settings } = useSettings()
  
  const [formData, setFormData] = useState({
    sku: '',
    title: '',
    brand: '',
    categorie: '',
    pa: '',
    stock: 0,
    weight: '',
    length: '',
    width: '',
    height: '',
    measurement: '',
    is_dangerous: false,
    is_dropshipping: false,
    is_clearance: false,
    desc_shopify: '',
    desc_html: '',
    batchcode: '',
  })
  const [titleMktpVariants, setTitleMktpVariants] = useState([])
  const [variantSkus, setVariantSkus] = useState([])
  const [variantProducts, setVariantProducts] = useState([])
  const [variantSkuInput, setVariantSkuInput] = useState('')
  const [editingVariantIndex, setEditingVariantIndex] = useState(null)
  const [loadingVariants, setLoadingVariants] = useState(false)
  const [hasVariants, setHasVariants] = useState(false)
  const [productVariants, setProductVariants] = useState([])
  const [mergedIntoSku, setMergedIntoSku] = useState('')
  const [mergedIntoTitle, setMergedIntoTitle] = useState('')
  const [productFamilyId, setProductFamilyId] = useState('')
  const [familyMembers, setFamilyMembers] = useState([])
  const [loadingFamilyMembers, setLoadingFamilyMembers] = useState(false)
  
  const [channels, setChannels] = useState({})
  const [channelImages, setChannelImages] = useState({})
  const [barcodes, setBarcodes] = useState([])
  const [singleBarcode, setSingleBarcode] = useState('') // For new products
  const [hashedSkus, setHashedSkus] = useState([]) // Read-only hashed SKUs
  const [metafields, setMetafields] = useState({})
  const [checklist, setChecklist] = useState({}) // SEO checklist from backend
  const [ecommerceImages, setEcommerceImages] = useState([]) // Array of {url, alt_text} objects
  const [logisticsImageFiles, setLogisticsImageFiles] = useState([])
  const [logisticsImageUrls, setLogisticsImageUrls] = useState([])
  const [imagesToDelete, setImagesToDelete] = useState([])
  const [certificates, setCertificates] = useState([])
  const [certificateFiles, setCertificateFiles] = useState([])
  const [certificateUrlsToDelete, setCertificateUrlsToDelete] = useState([])
  const [previewCertificate, setPreviewCertificate] = useState(null)
  const [loading, setLoading] = useState(false)
  const [enhancingPlainText, setEnhancingPlainText] = useState(false)
  const [enhancingHtml, setEnhancingHtml] = useState(false)
  const [showBarcodeModal, setShowBarcodeModal] = useState(false)
  const [showMetafieldsModal, setShowMetafieldsModal] = useState(false)
  const [showCategoryModal, setShowCategoryModal] = useState(false)
  const [showEcommerceImagesModal, setShowEcommerceImagesModal] = useState(false)
  const [showShopifyModal, setShowShopifyModal] = useState(false)
  const [productCategoryId, setProductCategoryId] = useState(null)
  const [allChannels, setAllChannels] = useState([])
  const [availableBrands, setAvailableBrands] = useState([])
  const [brandSearchTerm, setBrandSearchTerm] = useState('')
  const [showBrandDropdown, setShowBrandDropdown] = useState(false)
  const brandDropdownRef = useRef(null)
  const [languages, setLanguages] = useState([])
  const [languageNames, setLanguageNames] = useState({})
  const [sourceLanguage, setSourceLanguage] = useState('fr')
  const [targetLanguage, setTargetLanguage] = useState('')
  const [validatingImageDimensions, setValidatingImageDimensions] = useState(false)
  const [showSalesChannels, setShowSalesChannels] = useState(false)
  const [pushingChannelId, setPushingChannelId] = useState(null)
  const [pushingAllChannels, setPushingAllChannels] = useState(false)
  const [pushingVariantSku, setPushingVariantSku] = useState(null)
  const [pushingVariantsChannelId, setPushingVariantsChannelId] = useState(null)
  // Live per-channel {enabled, min_price, max_price} for each family variant, fetched on
  // demand and editable right in the Sales Channels "Family Variants" list before pushing.
  const [variantOwnChannels, setVariantOwnChannels] = useState({})
  const variantChannelsFetchRef = useRef({})
  // Preview of each family variant's own images, so the picker below can show them —
  // defaults to just the first (matching the backend's own default) unless overridden
  // in variantSelectedImages.
  const [variantOwnImages, setVariantOwnImages] = useState({})
  const variantImagesFetchRef = useRef({})
  // Explicit sku -> chosen image URLs. Array position 0 is the variant's dedicated Shopify
  // image (Shopify allows only one); anything after it is an extra pushed to the shared
  // product gallery only. Only set once the picker is touched for that variant.
  const [variantSelectedImages, setVariantSelectedImages] = useState({})
  const [aiImageSource, setAiImageSource] = useState('logistics')
  const [aiPrompts, setAiPrompts] = useState([{ id: 'prompt-1', value: '' }])
  const [aiSubmittingJob, setAiSubmittingJob] = useState(false)
  const [aiProcessingDueJobs, setAiProcessingDueJobs] = useState(false)
  const [aiJobs, setAiJobs] = useState([])
  const [selectedAiJobId, setSelectedAiJobId] = useState('')
  const [loadingAiJobs, setLoadingAiJobs] = useState(false)
  const [aiCancellingJobId, setAiCancellingJobId] = useState('')
  const [aiRejectingResultId, setAiRejectingResultId] = useState('')
  const [aiDeletingJobId, setAiDeletingJobId] = useState('')
  const [acceptedAiResult, setAcceptedAiResult] = useState(null)
  const [logisticsAnalysisText, setLogisticsAnalysisText] = useState('')
  const [logisticsAnalysisLoading, setLogisticsAnalysisLoading] = useState(false)
  const [aiLightboxUrl, setAiLightboxUrl] = useState(null)
  const aiLightboxStateRef = useRef({ zoom: 1, panX: 0, panY: 0 })
  const aiLightboxDragRef = useRef({ active: false, moved: false, startX: 0, startY: 0, startPanX: 0, startPanY: 0 })
  const [, forceAiLightboxUpdate] = useState(0)
  const [selectedAiSourceImageId, setSelectedAiSourceImageId] = useState('')
  const [showImageNameModal, setShowImageNameModal] = useState(false)
  const [imageNameInput, setImageNameInput] = useState('')
  const [imageNameExtension, setImageNameExtension] = useState('')
  const [primaryImageDisplayName, setPrimaryImageDisplayName] = useState('')
  const [pendingPrimaryImageFilename, setPendingPrimaryImageFilename] = useState('')
  const [primaryImageShopifyUrl, setPrimaryImageShopifyUrl] = useState('')
  const [logisticsImageFilePreviews, setLogisticsImageFilePreviews] = useState([])
  const certificateFileInputRef = useRef(null)
  const primaryImageUrl = primaryImageShopifyUrl || (ecommerceImages.length > 0 ? ecommerceImages[0].url : '')
  const productLoadRequestRef = useRef(0)
  const primaryImageRequestRef = useRef(0)
  const autoDeletingRejectedJobsRef = useRef(new Set())
  const aiJobsRequestRef = useRef(0)
  const lastOpenedProductKeyRef = useRef('')
  const currentLanguage = settings?.general?.language || preferences?.language || 'en'
  const [editLocale, setEditLocale] = useState(currentLanguage)
  const [switchingLocale, setSwitchingLocale] = useState(false)
  const localeDraftsRef = useRef({})
  const localeSwitchRequestRef = useRef(0)
  const isDirtyRef = useRef(false)
  const autoSaveIntervalRef = useRef(null)
  const performAutoSaveRef = useRef(null)
  const buildPayloadRef = useRef(null)
  const variantsSectionRef = useRef(null)
  const [autoSaveStatus, setAutoSaveStatus] = useState('idle') // 'idle' | 'pending' | 'saving' | 'saved'
  const [pendingDraftRestore, setPendingDraftRestore] = useState(null)
  const [showCombinePicker, setShowCombinePicker] = useState(false)
  const [combineSearchQuery, setCombineSearchQuery] = useState('')
  const [combineSearchResults, setCombineSearchResults] = useState([])
  const [combineSearching, setCombineSearching] = useState(false)
  const [combiningProduct, setCombiningProduct] = useState(false)
  const combineSearchDebounceRef = useRef(null)
  const resolveAiJobsProductKey = (override = '') => (
    override || lastOpenedProductKeyRef.current || product?.sku || product?.id || ''
  )
  const createAiPromptEntry = (value = '') => ({
    id: `prompt-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`,
    value,
  })
  const currentAiJob = aiJobs.find((job) => job.id === selectedAiJobId) || null
  const activeAiResultStatuses = new Set(['pending', 'submitted', 'processing'])
  const hasActiveAiResults = (job) => !!job?.prompts?.some((prompt) => (
    prompt.results?.some((result) => activeAiResultStatuses.has(result.status))
  ))
  const isAiJobFullyRejected = (job) => {
    const allResults = job?.prompts?.flatMap((prompt) => prompt.results || []) || []
    return allResults.length > 0 && allResults.every((result) => result.status === 'rejected')
  }
  const canCancelAiJob = (job) => !!job && hasActiveAiResults(job)
  const canDeleteAiJob = (job) => {
    if (!job) {
      return false
    }

    return !hasActiveAiResults(job)
  }

  const buildEcommerceImagesFromProduct = (fullProduct) => {
    const rawEcommerceImages = Array.isArray(fullProduct.ecommerce_images)
      ? fullProduct.ecommerce_images
          .map((img) => (
            typeof img === 'string'
              ? { url: img, alt_text: null }
              : {
                  url: img?.url,
                  alt_text: img?.alt_text || null,
                  shopify_media_ids: img?.shopify_media_ids || {},
                  shopify_image_urls: img?.shopify_image_urls || {},
                }
          ))
          .filter((img) => img.url)
      : []

    if (rawEcommerceImages.length > 0) {
      return rawEcommerceImages
    }

    if (Array.isArray(fullProduct.all_images) && fullProduct.all_images.length > 0) {
      return fullProduct.all_images
        .filter(Boolean)
        .map((url) => ({
          url,
          alt_text: null,
          shopify_media_ids: {},
          shopify_image_urls: {},
        }))
    }

    if (fullProduct.picture_url) {
      return [{ url: fullProduct.picture_url, alt_text: null }]
    }

    return []
  }

  const applyProductSnapshot = (snapshot = {}) => {
    setFormData({
      sku: snapshot.sku || '',
      title: snapshot.title || '',
      brand: snapshot.brand || '',
      categorie: snapshot.categorie || '',
      pa: snapshot.pa || '',
      stock: snapshot.stock || 0,
      weight: snapshot.weight || '',
      length: snapshot.length || '',
      width: snapshot.width || '',
      height: snapshot.height || '',
      measurement: snapshot.measurement || '',
      is_dangerous: !!snapshot.is_dangerous,
      is_dropshipping: !!snapshot.is_dropshipping,
      is_clearance: !!snapshot.is_clearance,
      desc_shopify: snapshot.desc_shopify || '',
      desc_html: snapshot.desc_html || '',
      batchcode: snapshot.batchcode || '',
    })
    setTitleMktpVariants(snapshot.title_MKTP_variants || [])
    setVariantSkus(snapshot.variant_skus || [])
    setHasVariants(!!snapshot.has_variants)
    setProductVariants(snapshot.product_variants || [])
    setMergedIntoSku(snapshot.merged_into_sku || '')
    setMergedIntoTitle(snapshot.merged_into_title || '')
    setProductFamilyId(snapshot.family_id || '')
    setChannels(snapshot.channels || {})
    setChannelImages(snapshot.channel_images || {})
    setBarcodes(snapshot.barcode || [])
    setHashedSkus(snapshot.hashed_skus || [])
    setMetafields(normalizeProductMetafieldsMap(snapshot.metafields))
    setChecklist(snapshot.checklist || {})
    setCertificates(snapshot.certificates || [])
    setCertificateFiles([])
    setCertificateUrlsToDelete([])
    setPreviewCertificate(null)
    setLogisticsImageFiles([])
    setEcommerceImages(buildEcommerceImagesFromProduct(snapshot))
    setPrimaryImageDisplayName('')
    setPendingPrimaryImageFilename('')
    setPrimaryImageShopifyUrl('')
    setLogisticsImageUrls(snapshot.real_img_link || [])
    setProductCategoryId(snapshot.category_id || null)
    setImagesToDelete([])
    setAiImageSource('logistics')
    setAiPrompts([createAiPromptEntry('')])
    setSelectedAiSourceImageId('')
  }

  useEffect(() => {
    if (!show) {
      clearInterval(autoSaveIntervalRef.current)
      isDirtyRef.current = false
      setAutoSaveStatus('idle')
      setPendingDraftRestore(null)
      setLogisticsAnalysisText('')
    }
  }, [show])

  useEffect(() => {
    if (!show || !product) return undefined
    const intervalId = setInterval(() => {
      if (isDirtyRef.current) {
        performAutoSaveRef.current?.()
      }
    }, 15000)
    autoSaveIntervalRef.current = intervalId
    return () => clearInterval(intervalId)
  }, [show, product?.sku, product?.id])

  useEffect(() => {
    if (!show || !product) return undefined
    const handleBeforeUnload = () => {
      if (!isDirtyRef.current) return
      const payload = buildPayloadRef.current?.()
      if (!payload) return
      const sku = (payload.sku || '').trim()
      if (!sku) return
      const token = localStorage.getItem('auth_token')
      const headers = { 'Content-Type': 'application/json' }
      if (token) headers['Authorization'] = `Bearer ${token}`
      fetch(`${window.location.protocol}//${window.location.host}/api/products/${sku}/`, {
        method: 'PUT',
        keepalive: true,
        headers,
        body: JSON.stringify(payload),
      })
    }
    window.addEventListener('beforeunload', handleBeforeUnload)
    return () => window.removeEventListener('beforeunload', handleBeforeUnload)
  }, [show, product?.sku, product?.id])

  useEffect(() => {
    if (show) {
      setLoading(false)

      const nextProductKey = product?.sku || product?.id || ''
      const productChanged = lastOpenedProductKeyRef.current !== nextProductKey
      let loadLangForProduct = null

      if (productChanged) {
        const openedFromClosedModal = lastOpenedProductKeyRef.current === ''
        lastOpenedProductKeyRef.current = nextProductKey
        localeDraftsRef.current = {}
        // Family variant channel/image previews are fetched once per SKU and cached for the
        // life of this ref — without clearing them here, reopening this modal (or navigating
        // to a sibling that shares a family member) would keep showing whatever that member's
        // data looked like at the last fetch, even after it changed (e.g. a new image pushed
        // from the sibling's own modal).
        variantChannelsFetchRef.current = {}
        variantImagesFetchRef.current = {}
        setVariantOwnChannels({})
        setVariantOwnImages({})
        setVariantSelectedImages({})
        const preferredLang = settings?.general?.language || preferences?.language || 'en'
        if (openedFromClosedModal) {
          setEditLocale(preferredLang)
          loadLangForProduct = preferredLang
        } else {
          loadLangForProduct = editLocale
        }
        setAcceptedAiResult(null)

        const cachedAiJobs = readAiJobsCache(nextProductKey)
        if (cachedAiJobs?.jobs?.length) {
          setAiJobs(cachedAiJobs.jobs)
          setSelectedAiJobId(cachedAiJobs.jobs[0]?.id || '')
        } else {
          setAiJobs([])
          setSelectedAiJobId('')
          setAcceptedAiResult(null)
        }

        if (nextProductKey) {
          void loadAiJobs({
            preserveSelection: false,
            silent: !!cachedAiJobs?.jobs?.length,
            productKeyOverride: nextProductKey,
          })
        }
      }

      if (allChannels.length === 0) {
        loadChannels()
      }
      if (availableBrands.length === 0) {
        loadBrands()
      }
      if (languages.length === 0) {
        loadLanguages()
      }

      if (product) {
        loadProductData(product, { lang: productChanged ? loadLangForProduct : undefined })
      } else {
        resetForm()
      }
    } else {
      lastOpenedProductKeyRef.current = ''
      setLoading(false)
      setPushingAllChannels(false)
    }
  }, [show, product?.sku, product?.id])

  useEffect(() => {
    if (show && product && editLocale) {
      setTargetLanguage(editLocale)
    }
  }, [show, product?.sku, product?.id, editLocale])

  useEffect(() => {
    if (!show || !product?.sku) return
    apiClient.getLogisticsAnalysis(product.sku)
      .then((result) => {
        if (result?.formatted_text) setLogisticsAnalysisText(result.formatted_text)
      })
      .catch(() => {})
  }, [show, product?.sku])

  useEffect(() => {
    const previews = logisticsImageFiles.map((file, index) => ({
      id: `logistics-file-${index}`,
      file,
      previewUrl: URL.createObjectURL(file),
      label: file.name || `Logistics upload ${index + 1}`,
    }))
    setLogisticsImageFilePreviews(previews)

    return () => {
      previews.forEach((preview) => URL.revokeObjectURL(preview.previewUrl))
    }
  }, [logisticsImageFiles])

  useEffect(() => {
    const requestId = primaryImageRequestRef.current + 1
    primaryImageRequestRef.current = requestId

    const loadPrimaryImageDisplayName = async () => {
      if (!show || !primaryImageUrl) {
        setPrimaryImageDisplayName('')
        setPrimaryImageShopifyUrl('')
        return
      }

      try {
        const image = await apiClient.getImageByUrl(primaryImageUrl)
        if (requestId !== primaryImageRequestRef.current) {
          return
        }
        setPrimaryImageDisplayName(image?.filename || '')
        setPendingPrimaryImageFilename('')
        setPrimaryImageShopifyUrl(image?.shopify_url || '')
        if (image?.shopify_url && image.shopify_url !== primaryImageUrl) {
          setEcommerceImages((prev) => {
            if (!prev.length) {
              return prev
            }

            const nextImages = [...prev]
            nextImages[0] = {
              ...nextImages[0],
              url: image.shopify_url,
            }
            return nextImages
          })
        } else if (image?.url && image.url !== primaryImageUrl) {
          setEcommerceImages((prev) => {
            if (!prev.length) {
              return prev
            }

            const nextImages = [...prev]
            nextImages[0] = {
              ...nextImages[0],
              url: image.url,
            }
            return nextImages
          })
        }
      } catch (error) {
        if (requestId !== primaryImageRequestRef.current) {
          return
        }
        console.error('Failed to load image metadata:', error)
        setPrimaryImageDisplayName('')
        setPrimaryImageShopifyUrl('')
      }
    }

    loadPrimaryImageDisplayName()

    return () => {
      if (primaryImageRequestRef.current === requestId) {
        primaryImageRequestRef.current += 1
      }
    }
  }, [show, primaryImageUrl])

  useEffect(() => {
    const handleClickOutside = (event) => {
      if (brandDropdownRef.current && !brandDropdownRef.current.contains(event.target)) {
        setShowBrandDropdown(false)
      }
    }

    if (showBrandDropdown) {
      document.addEventListener('mousedown', handleClickOutside)
    }

    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
    }
  }, [showBrandDropdown])

  useEffect(() => {
    if (!show || aiJobs.length === 0) {
      return
    }

    const fullyRejectedJobs = aiJobs.filter((job) => isAiJobFullyRejected(job))
    if (fullyRejectedJobs.length === 0) {
      return
    }

    fullyRejectedJobs.forEach((job) => {
      if (autoDeletingRejectedJobsRef.current.has(job.id)) {
        return
      }

      autoDeletingRejectedJobsRef.current.add(job.id)

      apiClient.deleteAiImageJob(job.id)
        .then(() => {
          setAiJobs((prev) => {
            const updatedJobs = prev.filter((existingJob) => existingJob.id !== job.id)
            writeAiJobsCache(resolveAiJobsProductKey(), updatedJobs)
            return updatedJobs
          })
          setSelectedAiJobId((prev) => (prev === job.id ? '' : prev))
          setAcceptedAiResult((prev) => (prev?.jobId === job.id ? null : prev))
          showToast('All AI renders were rejected, so the job was deleted', 'success')
        })
        .catch((error) => {
          console.error('Failed to auto-delete fully rejected AI job:', error)
        })
        .finally(() => {
          autoDeletingRejectedJobsRef.current.delete(job.id)
        })
    })
  }, [show, aiJobs, showToast])

  const loadLanguages = async () => {
    try {
      const response = await apiClient.getSupportedLanguages()
      if (response?.languages) {
        setLanguages(response.languages)
        setLanguageNames(response.language_names || {})
        const currentLang = settings?.general?.language || preferences?.language || 'en'
        setTargetLanguage('')
        setSourceLanguage('fr')
      }
    } catch (error) {
      console.error('Failed to load languages:', error)
    }
  }

  const loadChannels = async () => {
    try {
      const response = await apiClient.getChannels({ limit: 1000 })
      if (response?.channels) {
        setAllChannels(response.channels)
      }
    } catch (error) {
      console.error('Failed to load channels:', error)
    }
  }

  const handleRequestPushProduct = async (channel) => {
    const sku = (formData.sku || '').trim()
    if (!sku) {
      showToast('Save the product with a SKU before pushing to a channel', 'warning')
      return
    }
    try {
      setPushingChannelId(channel.id)
      if (isDirtyRef.current) {
        await performAutoSaveRef.current?.()
      }
      showToast('Pushing…', 'info')
      await apiClient.updateProduct(sku, { channels, channel_images: channelImages, lang: editLocale })
      apiClient.clearCache()
      const explicit = channelImages[channel.name] ?? null
      let selectedImages = explicit
      if (selectedImages == null) {
        // No explicit selection — default to images already on Shopify for this channel
        // so we don't accidentally add every image or wipe the current state.
        const langKey = getChannelLangKey(channel)
        if (langKey) {
          const onShopify = ecommerceImages
            .filter((img) => !!img.shopify_media_ids?.[langKey])
            .map((img) => img.url)
          selectedImages = onShopify.length > 0 ? onShopify : null
        }
      }
      await apiClient.pushProductToChannel(sku, channel.id, selectedImages)
      apiClient.clearCache()

      // Refresh ecommerce image metadata so the green/grey Shopify indicators update immediately.
      // The backend writes updated shopify_media_ids to Firebase before returning the response.
      try {
        const fresh = await apiClient.getProduct(sku)
        if (fresh) {
          setEcommerceImages(buildEcommerceImagesFromProduct(fresh))
          // Clear the explicit selection — the updated green dots are now the implicit default.
          setChannelImages((prev) => ({ ...prev, [channel.name]: null }))
        }
      } catch (refreshErr) {
        console.warn('Failed to refresh product images after push:', refreshErr)
      }

      showToast(`Pushed to ${channel.name}`, 'success')
    } catch (err) {
      console.error('Push to channel failed:', err)
      showToast(err.message || 'Failed to push product to channel', 'error')
    } finally {
      setPushingChannelId(null)
    }
  }

  const ensureVariantChannelsLoaded = async (sku) => {
    if (variantChannelsFetchRef.current[sku]) return
    variantChannelsFetchRef.current[sku] = true
    try {
      const fresh = await apiClient.getProduct(sku)
      setVariantOwnChannels((prev) => ({ ...prev, [sku]: fresh?.channels || {} }))
    } catch (err) {
      console.warn(`Failed to load channels for variant ${sku}:`, err)
      setVariantOwnChannels((prev) => ({ ...prev, [sku]: {} }))
    }
  }

  // Preview of each variant's own images (full objects, including shopify_media_ids so the
  // picker can show each image's own on-Shopify sync status) — mirrors the backend's own
  // selection (first of ecommerce_images, falling back to all_images) so what's shown here
  // matches exactly what the family push actually assigns to that variant.
  const ensureVariantImagesLoaded = async (sku) => {
    if (variantImagesFetchRef.current[sku]) return
    variantImagesFetchRef.current[sku] = true
    try {
      const fresh = await apiClient.getProduct(sku)
      const images = fresh ? buildEcommerceImagesFromProduct(fresh) : []
      setVariantOwnImages((prev) => ({ ...prev, [sku]: images }))
    } catch (err) {
      console.warn(`Failed to load images for variant ${sku}:`, err)
      setVariantOwnImages((prev) => ({ ...prev, [sku]: [] }))
    }
  }

  // Eager-load every connected variant's own channels + image preview up front so the
  // Sales Channels "Family Variants" list has real data as soon as it renders.
  useEffect(() => {
    if (!show) return
    productVariants.forEach((v) => {
      if (!v.sku) return
      void ensureVariantChannelsLoaded(v.sku)
      void ensureVariantImagesLoaded(v.sku)
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [show, productVariants.map((v) => v.sku).join(',')])

  // Edits stay local (mirrors the variant sub-object, `enabled` included, to avoid a partial
  // write wiping it) until the next push, when the caller flushes them to the variant's own doc.
  // Default `enabled: false` when nothing was loaded yet — editing a price must never be what
  // silently turns a channel on for a variant.
  const handleVariantChannelPriceChange = (channelName, variantSku, field, value) => {
    setVariantOwnChannels((prev) => {
      const current = prev[variantSku]?.[channelName] || { enabled: false, min_price: 0, max_price: 1000 }
      return {
        ...prev,
        [variantSku]: {
          ...(prev[variantSku] || {}),
          [channelName]: { ...current, [field]: value === '' ? 0 : parseFloat(value) },
        },
      }
    })
  }

  // Manages a variant's image selection. Shopify only allows one image actually attached to
  // a variant, so array position 0 is that dedicated/"green" image; anything after it is just
  // an extra pushed to the shared product gallery, not attached to this variant specifically.
  //
  // Unchecking the green image must not silently hand the green slot to whichever blue image
  // happens to be next. Instead position 0 becomes `null`, a "nothing dedicated right now"
  // placeholder: existing blues stay blue, and only the next newly-picked image takes the
  // green slot. Clicking an already-picked image (green or blue) always just unchecks it.
  // If a push happens while the slot is still `null` (never repicked), `null` is stripped
  // before sending so whichever blue was checked earliest quietly becomes the one actually
  // pushed — without ever being shown as green.
  const handleVariantImageToggle = (variantSku, url) => {
    setVariantSelectedImages((prev) => {
      const current = prev[variantSku]
        ?? (variantOwnImages[variantSku]?.map((img) => img.url).slice(0, 1) || [])
      let updated
      if (current.includes(url)) {
        const wasDedicated = current[0] === url
        const rest = current.filter((u) => u !== url)
        updated = wasDedicated ? [null, ...rest] : rest
      } else if (current[0] === null) {
        updated = [url, ...current.slice(1)]
      } else {
        updated = [...current, url]
      }
      return { ...prev, [variantSku]: updated }
    })
  }

  // Flushes any locally-edited variant channel price to that variant's own product doc right
  // before pushing, so the push (which reads each member's live channels[channel].max_price)
  // picks up the new value.
  const flushVariantChannelPrices = async (channelName, selectedSkus) => {
    for (const variantSku of selectedSkus) {
      const edited = variantOwnChannels[variantSku]?.[channelName]
      if (!edited) continue
      try {
        await apiClient.updateProduct(variantSku, { channels: { [channelName]: edited } })
      } catch (err) {
        console.warn(`Failed to save price for ${variantSku} on ${channelName}:`, err)
      }
    }
  }

  // Pushes this product + selected variants as ONE Shopify product with native variants, via
  // the backing product_families record the backend gets-or-creates automatically — there's
  // no dedicated family-management UI, the host only exists for Shopify's benefit.
  const handlePushProductAsHost = async (channel, sku, selectedSkus) => {
    try {
      setPushingVariantsChannelId(channel.id)
      if (isDirtyRef.current) {
        await performAutoSaveRef.current?.()
      }
      showToast(`Pushing to ${channel.name}…`, 'info')
      await apiClient.updateProduct(sku, { channels, lang: editLocale })
      apiClient.clearCache()
      await flushVariantChannelPrices(channel.name, selectedSkus)
      // Strip the "nothing dedicated right now" `null` placeholder — the backend only ever
      // sees real URLs, whichever ends up first there quietly becomes the dedicated image.
      const memberImageUrls = Object.fromEntries(
        Object.entries(variantSelectedImages).map(([memberSku, urls]) => [
          memberSku,
          (urls || []).filter(Boolean),
        ])
      )
      const primaryChoices = channelImages[channel.name]
      if (primaryChoices?.length > 0) {
        memberImageUrls[sku] = primaryChoices
      }
      const result = await apiClient.pushProductAsFamilyToChannel(
        sku,
        channel.id,
        selectedSkus,
        memberImageUrls
      )
      apiClient.clearCache()
      if (result?.skipped) {
        showToast(result.reason || 'Push skipped', 'warning', SKU_WARNING_TOAST_MS)
      } else {
        const count = (result?.succeeded || []).length
        const existingListingSkus = result?.existing_listing_skus || []
        const base = `Pushed ${count} variant${count === 1 ? '' : 's'} as one product to ${channel.name}`
        if (existingListingSkus.length > 0) {
          showToast(
            `${base}. Already exist as separate Shopify products — delete them manually in Shopify, then push again: ${existingListingSkus.join(', ')}`,
            'warning',
            SKU_WARNING_TOAST_MS
          )
        } else {
          showToast(base, 'success')
        }
      }
    } catch (err) {
      console.error('Push as one Shopify product failed:', err)
      showToast(err.message || 'Failed to push product family to channel', 'error')
    } finally {
      setPushingVariantsChannelId(null)
    }
  }

  // Pushes this product plus every connected variant as ONE Shopify product with native
  // variants. Family membership alone decides this — no manual per-variant selection and
  // no separate-listings mode; a variant connected to the family always pushes as part
  // of it.
  const handlePushProductWithVariants = async (channel) => {
    const sku = (formData.sku || product?.sku || '').trim()
    if (!sku) {
      showToast('Save the product with a SKU before pushing to a channel', 'warning')
      return
    }
    const selectedSkus = productVariants.filter((v) => v.sku).map((v) => v.sku)
    await handlePushProductAsHost(channel, sku, selectedSkus)
  }

  const handlePushProductToAllChannels = async () => {
    const sku = (formData.sku || product?.sku || '').trim()
    if (!sku) {
      showToast('Save the product with a SKU before pushing to channels', 'warning')
      return
    }
    try {
      setPushingAllChannels(true)
      if (isDirtyRef.current) {
        await performAutoSaveRef.current?.()
      }
      showToast('Pushing to all channels…', 'info')
      const result = await apiClient.pushProductToAllChannels(sku)
      apiClient.clearCache()
      const succeeded = result?.succeed_channel_names || []
      const failed = result?.failed_channel_names || []
      if (failed.length === 0 && succeeded.length > 0) {
        showToast(`Pushed to ${succeeded.join(', ')}`, 'success')
      } else if (succeeded.length === 0 && failed.length > 0) {
        showToast(`Push failed for all channels — ${failed.join(', ')}`, 'error')
      } else if (succeeded.length > 0 && failed.length > 0) {
        showToast(`Pushed to ${succeeded.join(', ')} — failed: ${failed.join(', ')}`, 'warning')
      } else {
        showToast('No channels were processed', 'warning')
      }
    } catch (err) {
      console.error('Push to all channels failed:', err)
      showToast(err.message || 'Failed to push product to channels', 'error')
    } finally {
      setPushingAllChannels(false)
    }
  }

  // Variants-section counterpart of handlePushProductToAllChannels: pushes this product PLUS
  // every connected variant as one native-variant Shopify product, to every channel this
  // product currently has active (not just one channel like the per-channel checkbox).
  const handlePushFamilyToAllChannels = async () => {
    const sku = (formData.sku || product?.sku || '').trim()
    if (!sku) {
      showToast('Save the product with a SKU before pushing to channels', 'warning')
      return
    }
    const memberSkus = productVariants.map((v) => v.sku).filter(Boolean)
    // Only Shopify is implemented for this push path — other providers (Nekan Super Trader,
    // Amazon, Temu, etc.) are silently skipped here rather than attempted and reported as
    // failures, since they were never going to work.
    const activeChannels = allChannels.filter((c) => {
      if (c.provider !== 'shopify') return false
      const data = channels[c.name]
      return typeof data === 'boolean' ? data : !!data?.enabled
    })
    if (activeChannels.length === 0) {
      showToast('No active Shopify channels for this product', 'warning')
      return
    }
    try {
      setPushingAllChannels(true)
      if (isDirtyRef.current) {
        await performAutoSaveRef.current?.()
      }
      showToast('Pushing to all active channels…', 'info')
      await apiClient.updateProduct(sku, { channels, channel_images: channelImages, lang: editLocale })
      apiClient.clearCache()

      // "skipped" (no member has this channel enabled) and per-member exclusions
      // (some members lack the channel but the rest still pushed) are expected, not errors —
      // only a thrown/caught exception counts as a real failure.
      const succeeded = []
      const skippedChannels = []
      const failed = []
      const existingListingBySkuChannel = []
      for (const channel of activeChannels) {
        try {
          const result = await apiClient.pushProductAsFamilyToChannel(sku, channel.id, memberSkus)
          if (result?.skipped) {
            skippedChannels.push(`${channel.name}: ${result.reason || 'skipped'}`)
          } else {
            const existingListingSkus = result?.existing_listing_skus || []
            succeeded.push(
              existingListingSkus.length > 0
                ? `${channel.name} (skipped ${existingListingSkus.join(', ')})`
                : channel.name
            )
            if (existingListingSkus.length > 0) {
              existingListingBySkuChannel.push(`${channel.name}: ${existingListingSkus.join(', ')}`)
            }
          }
        } catch (err) {
          console.error(`Push family to ${channel.name} failed:`, err)
          failed.push(`${channel.name}: ${err.message || 'Push failed'}`)
        }
      }
      apiClient.clearCache()

      if (failed.length > 0) {
        const summary = [
          succeeded.length ? `Pushed: ${succeeded.join(', ')}` : null,
          `Failed: ${failed.join(' · ')}`,
        ].filter(Boolean).join(' — ')
        showToast(summary, succeeded.length > 0 ? 'warning' : 'error')
      } else if (skippedChannels.length > 0) {
        const summary = [
          succeeded.length ? `Pushed: ${succeeded.join(', ')}` : null,
          `Skipped: ${skippedChannels.join(' · ')}`,
        ].filter(Boolean).join(' — ')
        showToast(summary, 'warning')
      } else if (succeeded.length > 0) {
        showToast(`Pushed to ${succeeded.join(', ')}`, 'success')
      } else {
        showToast('No channels were processed', 'warning')
      }

      // Separate, long-lived toast so the SKUs (which need to be deleted manually in Shopify
      // before re-pushing) stay on screen long enough to actually copy, instead of getting
      // buried inside the general status toast above.
      if (existingListingBySkuChannel.length > 0) {
        showToast(
          `Already exist as separate Shopify products — delete manually, then push again: ${existingListingBySkuChannel.join(' · ')}`,
          'warning',
          SKU_WARNING_TOAST_MS
        )
      }
    } catch (err) {
      console.error('Push family to all channels failed:', err)
      showToast(err.message || 'Failed to push product family to channels', 'error')
    } finally {
      setPushingAllChannels(false)
    }
  }

  // Pushes a connected variant product (not necessarily the one currently open in
  // this modal) to all of its active channels — pushes a sibling straight from the
  // Variants section without navigating to it first.
  const handlePushVariantProduct = async (targetSku) => {
    const cleanSku = (targetSku || '').trim()
    if (!cleanSku) {
      return
    }
    try {
      setPushingVariantSku(cleanSku)
      showToast('Pushing to all channels…', 'info')
      const result = await apiClient.pushProductToAllChannels(cleanSku)
      apiClient.clearCache()
      const succeeded = result?.succeed_channel_names || []
      const failed = result?.failed_channel_names || []
      if (failed.length === 0 && succeeded.length > 0) {
        showToast(`Pushed to ${succeeded.length} channel${succeeded.length === 1 ? '' : 's'}`, 'success')
      } else if (succeeded.length === 0 && failed.length > 0) {
        showToast('Push failed for all channels', 'error')
      } else if (succeeded.length > 0 && failed.length > 0) {
        showToast(`Pushed to ${succeeded.length} channel${succeeded.length === 1 ? '' : 's'}, ${failed.length} failed`, 'warning')
      } else {
        showToast('No channels were processed', 'warning')
      }
    } catch (err) {
      console.error(`Push to all channels failed for ${cleanSku}:`, err)
      showToast(err.message || 'Failed to push product to channels', 'error')
    } finally {
      setPushingVariantSku(null)
    }
  }

  const loadBrands = async () => {
    try {
      const response = await apiClient.getBrands({ limit: 1000 })
      if (response?.brands) {
        setAvailableBrands(response.brands)
      }
    } catch (error) {
      console.error('Failed to load brands:', error)
    }
  }

  const applyCategoryMetafieldSchema = async (nextCategoryId, nextCategoryPath) => {
    const resolvedCategoryId = String(nextCategoryId || '').trim()

    setProductCategoryId(resolvedCategoryId || null)
    setFormData(prev => ({
      ...prev,
      categorie: nextCategoryPath || '',
    }))
    markDirty()

    if (!resolvedCategoryId) {
      setMetafields({})
      markDirty()
      return
    }

    try {
      const categoriesResponse = await apiClient.getCategoryManagementCategories()
      const categories = categoriesResponse?.categories || []
      const matchingCategory = categories.find(
        (category) => String(category.id) === resolvedCategoryId
      )
      const categoryMetafields = matchingCategory?.metafields || {}

      setMetafields((prev) => {
        const nextMetafields = {}
        Object.keys(categoryMetafields).forEach((key) => {
          const definition = categoryMetafields[key]
          const defaultValue =
            typeof definition === 'object' && definition !== null
              ? (definition.default_value || '')
              : ''
          nextMetafields[key] = prev[key] ?? defaultValue
        })
        return nextMetafields
      })
      markDirty()
    } catch (error) {
      console.error('Failed to refresh category metafields:', error)
      showToast('Category updated, but failed to refresh metafields', 'warning')
    }
  }

  // Sorts object keys recursively so two structurally-equal objects with
  // different key insertion order still stringify identically.
  const stableStringify = (value) => {
    if (Array.isArray(value)) {
      return `[${value.map(stableStringify).join(',')}]`
    }
    if (value && typeof value === 'object') {
      const keys = Object.keys(value).sort()
      return `{${keys.map((key) => `${JSON.stringify(key)}:${stableStringify(value[key])}`).join(',')}}`
    }
    return JSON.stringify(value)
  }

  // Normalizes either a localStorage draft or a freshly-fetched product into the
  // same comparable shape, so a stale draft that was already persisted by the
  // background autosave (fired on close, not awaited) can be told apart from a
  // draft holding real unsaved changes.
  const buildDraftComparisonKey = (data) => {
    const toNumberOrNull = (v) => {
      const n = parseFloat(v)
      return Number.isFinite(n) ? n : null
    }
    return stableStringify({
      title: data.title || '',
      desc_shopify: data.desc_shopify || '',
      desc_html: data.desc_html || '',
      title_MKTP_variants: (data.title_MKTP_variants || []).filter((v) => String(v).trim() !== ''),
      brand: data.brand || '',
      categorie: data.categorie || '',
      measurement: data.measurement || '',
      batchcode: data.batchcode || '',
      pa: toNumberOrNull(data.pa),
      stock: parseInt(data.stock) || 0,
      weight: toNumberOrNull(data.weight),
      length: toNumberOrNull(data.length),
      width: toNumberOrNull(data.width),
      height: toNumberOrNull(data.height),
      is_dangerous: !!data.is_dangerous,
      is_dropshipping: !!data.is_dropshipping,
      is_clearance: !!data.is_clearance,
      channels: data.channels || {},
      channel_images: data.channel_images || {},
      ecommerce_images: (data.ecommerce_images || []).map((img) => img.url),
      real_img_link: data.real_img_link || [],
      certificates: (data.certificates || []).map((cert) => cert.url),
      barcode: data.barcode || [],
      metafields: data.metafields || {},
      checklist: data.checklist || {},
    })
  }

  const buildAutoSavePayload = () => {
    const sku = (formData.sku || '').trim()
    if (!sku || !product) return null
    const nextEcommerceImages = [...ecommerceImages]
    // formData always reflects the active locale's current edits (handleChange writes straight
    // into it, and switchEditLocale/handleTranslateFromFrenchAndPersist reseed it on locale
    // change) — localeDraftsRef is only a cache for *other* locales' drafts, so it must never be
    // preferred here: typing a title update it alone, leaving the ref stale and silently
    // discarding the edit on save.
    return {
      ...formData,
      title_MKTP_variants: titleMktpVariants.filter((v) => String(v).trim() !== ''),
      pa: formData.pa ? parseFloat(formData.pa) : null,
      stock: parseInt(formData.stock) || 0,
      weight: parseFloat(String(formData.weight ?? '').trim()) || null,
      length: formData.length ? parseFloat(formData.length) : null,
      width: formData.width ? parseFloat(formData.width) : null,
      height: formData.height ? parseFloat(formData.height) : null,
      channels,
      channel_images: channelImages,
      picture_url: nextEcommerceImages.length > 0 ? nextEcommerceImages[0].url : null,
      all_images: nextEcommerceImages.map((img) => img.url).filter(Boolean),
      ecommerce_images: nextEcommerceImages,
      real_img_link: logisticsImageUrls,
      certificates,
      barcode: barcodes,
      metafields,
      checklist,
      lang: editLocale,
    }
  }

  const performAutoSave = async () => {
    if (!product) return
    const payload = buildAutoSavePayload()
    if (!payload) return
    const sku = payload.sku

    // Write to localStorage as safety net before the network request
    try {
      localStorage.setItem(`product_draft_${sku}`, JSON.stringify({ ...payload, _draftAt: Date.now() }))
    } catch (e) {}

    setAutoSaveStatus('saving')
    try {
      let finalPayload = payload
      if (logisticsImageFiles.length > 0) {
        const base64Images = await Promise.all(logisticsImageFiles.map((f) => fileToBase64(f)))
        const uploadResponse = await apiClient.uploadProductGalleryImages(sku, base64Images)
        if (uploadResponse?.uploaded_urls) {
          const mergedUrls = [...(payload.real_img_link || []), ...uploadResponse.uploaded_urls]
          finalPayload = { ...finalPayload, real_img_link: mergedUrls }
          setLogisticsImageUrls(mergedUrls)
          setLogisticsImageFiles([])
        }
      }

      let nextCertificates = finalPayload.certificates || []
      let certificatesChanged = false
      if (certificateFiles.length > 0) {
        const certificatePayload = await formatCertificatePayload(certificateFiles)
        const uploadResponse = await apiClient.uploadProductCertificates(sku, certificatePayload)
        if (uploadResponse?.uploaded_files) {
          nextCertificates = [...nextCertificates, ...uploadResponse.uploaded_files]
        }
        certificatesChanged = true
        setCertificateFiles([])
      }
      if (certificateUrlsToDelete.length > 0) {
        try {
          await apiClient.deleteProductCertificates(sku, certificateUrlsToDelete)
        } catch (err) {
          console.warn('Failed to delete some certificates:', err)
        }
        nextCertificates = nextCertificates.filter(
          (certificate) => !certificateUrlsToDelete.includes(certificate.url)
        )
        certificatesChanged = true
        setCertificateUrlsToDelete([])
      }
      if (certificatesChanged) {
        finalPayload = { ...finalPayload, certificates: nextCertificates }
        setCertificates(nextCertificates)
      }

      await apiClient.updateProduct(sku, finalPayload)
      apiClient.clearCache()
      isDirtyRef.current = false
      try { localStorage.removeItem(`product_draft_${sku}`) } catch (e) {}
      setAutoSaveStatus('saved')
      setTimeout(() => setAutoSaveStatus('idle'), 2000)
    } catch (err) {
      console.error('Auto-save failed:', err)
      setAutoSaveStatus('pending') // keep pending so the next interval retries
    }
  }
  // Keep refs current so interval/event handlers always call the latest closure
  performAutoSaveRef.current = performAutoSave
  buildPayloadRef.current = buildAutoSavePayload

  const markDirty = () => {
    if (!product) return
    isDirtyRef.current = true
    setAutoSaveStatus('pending')
    // Write to localStorage immediately so SPA navigation (no beforeunload) doesn't lose data.
    // buildPayloadRef holds the previous render's closure — one change behind, acceptable as a safety net.
    const snapshot = buildPayloadRef.current?.()
    if (snapshot?.sku) {
      try {
        localStorage.setItem(`product_draft_${snapshot.sku}`, JSON.stringify({ ...snapshot, _draftAt: Date.now() }))
      } catch (e) {}
    }
  }

  const commitLocaleDraft = (lang) => {
    if (!lang) {
      return
    }
    localeDraftsRef.current[lang] = {
      title: formData.title,
      desc_shopify: formData.desc_shopify,
      desc_html: formData.desc_html,
      title_MKTP_variants: [...titleMktpVariants],
    }
  }

  const seedLocaleDraftFromProduct = (lang, fullProduct) => {
    if (!lang || !fullProduct) {
      return
    }
    localeDraftsRef.current[lang] = {
      title: fullProduct.title || '',
      desc_shopify: fullProduct.desc_shopify || '',
      desc_html: fullProduct.desc_html || '',
      title_MKTP_variants: Array.isArray(fullProduct.title_MKTP_variants)
        ? [...fullProduct.title_MKTP_variants]
        : [],
    }
  }

  const switchEditLocale = async (nextLang) => {
    if (!product || !nextLang || nextLang === editLocale) {
      return
    }
    commitLocaleDraft(editLocale)
    setSwitchingLocale(true)
    const requestId = localeSwitchRequestRef.current + 1
    localeSwitchRequestRef.current = requestId
    try {
      let payload = localeDraftsRef.current[nextLang]
      if (!payload) {
        const productId = product.sku || product.id
        const p = await apiClient.getProduct(productId, { lang: nextLang })
        if (requestId !== localeSwitchRequestRef.current) {
          return
        }
        payload = {
          title: p.title || '',
          desc_shopify: p.desc_shopify || '',
          desc_html: p.desc_html || '',
          title_MKTP_variants: Array.isArray(p.title_MKTP_variants) ? [...p.title_MKTP_variants] : [],
        }
        localeDraftsRef.current[nextLang] = payload
      }
      if (requestId !== localeSwitchRequestRef.current) {
        return
      }
      setEditLocale(nextLang)
      setFormData((prev) => ({
        ...prev,
        title: payload.title,
        desc_shopify: payload.desc_shopify,
        desc_html: payload.desc_html,
      }))
      setTitleMktpVariants(payload.title_MKTP_variants || [])
    } catch (error) {
      if (requestId !== localeSwitchRequestRef.current) {
        return
      }
      console.error('Failed to switch locale:', error)
      showToast(error.message || 'Failed to load this language', 'error')
    } finally {
      if (requestId === localeSwitchRequestRef.current) {
        setSwitchingLocale(false)
      }
    }
  }

  const handleTranslateFromFrenchAndPersist = async () => {
    if (!product || editLocale === 'fr') {
      return
    }
    const sku = product.sku || product.id
    try {
      showToast('Translating…', 'info')
      const response = await apiClient.translateWithAI(sku, 'fr', editLocale)
      const title = response.translated_title || ''
      const desc_shopify = response.translated_shopify_description || ''
      const desc_html = response.translated_html_description || ''
      const mktp = Array.isArray(response.translated_title_MKTP_variants)
        ? response.translated_title_MKTP_variants
        : []
      setFormData((prev) => ({
        ...prev,
        title,
        desc_shopify,
        desc_html,
      }))
      setTitleMktpVariants(mktp)
      localeDraftsRef.current[editLocale] = {
        title,
        desc_shopify,
        desc_html,
        title_MKTP_variants: mktp,
      }
      await apiClient.updateProduct(sku, {
        lang: editLocale,
        title,
        desc_shopify,
        desc_html,
        title_MKTP_variants: mktp.filter((v) => String(v).trim() !== ''),
      })
      apiClient.clearCache()
      showToast('Saved', 'success')
    } catch (error) {
      console.error('Translate from French failed:', error)
      showToast(error.message || 'Failed to translate from French', 'error')
    }
  }

  const loadProductData = async (productData, options = {}) => {
    const requestId = productLoadRequestRef.current + 1
    productLoadRequestRef.current = requestId
    const fetchLang = options.lang ?? editLocale

    try {
      setLoading(true)
      applyProductSnapshot(productData)
      setVariantSkus([])
      setVariantProducts([])
      setVariantSkuInput('')
      setEditingVariantIndex(null)

      const productId = productData.sku || productData.id
      let fullProduct = null
      let lastError = null

      for (let attempt = 0; attempt < 2; attempt += 1) {
        try {
          fullProduct = await apiClient.getProduct(productId, { lang: fetchLang })
          break
        } catch (error) {
          lastError = error
          const isNetworkFetchError = error?.message === 'Failed to fetch'
          if (!isNetworkFetchError || attempt === 1) {
            throw error
          }
          await new Promise((resolve) => setTimeout(resolve, 350))
        }
      }

      if (!fullProduct) {
        throw lastError || new Error('Failed to load product')
      }
      if (requestId !== productLoadRequestRef.current) {
        return
      }
      applyProductSnapshot(fullProduct)
      seedLocaleDraftFromProduct(fetchLang, fullProduct)

      // Check for an unsaved local draft from a previous interrupted session.
      // Closing the modal fires the last autosave in the background without
      // waiting for it (so Close stays instant) — by the time this product is
      // reopened, that save has usually already landed, so only warn if the
      // draft's content actually still differs from what's on the server now.
      try {
        const draftRaw = localStorage.getItem(`product_draft_${productId}`)
        if (draftRaw) {
          const draft = JSON.parse(draftRaw)
          const draftAge = Date.now() - (draft._draftAt || 0)
          if (draftAge >= 30 * 60 * 1000) {
            localStorage.removeItem(`product_draft_${productId}`)
          } else if (buildDraftComparisonKey(draft) === buildDraftComparisonKey(fullProduct)) {
            localStorage.removeItem(`product_draft_${productId}`)
          } else {
            setPendingDraftRestore(draft)
          }
        }
      } catch (e) {}

      const ecommerceImagesData = buildEcommerceImagesFromProduct(fullProduct)
      if (ecommerceImagesData.length > 0) {
        const isValidDimensions = await validateImageDimensions(ecommerceImagesData)
        setChecklist(prev => ({
          ...prev,
          image_dimensions_1200x1200: isValidDimensions
        }))
      }
    } catch (error) {
      if (requestId !== productLoadRequestRef.current) {
        return
      }
      console.error('Failed to load product:', error)

      showToast(
        'Could not fetch full product details. Loaded available data; please retry if needed.',
        'warning'
      )
    } finally {
      if (requestId === productLoadRequestRef.current) {
        setLoading(false)
      }
    }
  }

  const resetForm = () => {
    setFormData({
      sku: '',
      title: '',
      brand: '',
      categorie: '',
      pa: '',
      stock: 0,
      weight: '',
      length: '',
      width: '',
      height: '',
      measurement: '',
      is_dangerous: false,
      is_dropshipping: false,
      is_clearance: false,
      desc_shopify: '',
      desc_html: '',
      batchcode: '',
    })
    setTitleMktpVariants([])
    setVariantSkus([])
    setVariantProducts([])
    setVariantSkuInput('')
    setEditingVariantIndex(null)
    setHasVariants(false)
    setProductVariants([])
    setMergedIntoSku('')
    setMergedIntoTitle('')
    setChannels({})
    setChannelImages({})
    setBarcodes([])
    setSingleBarcode('')
    setHashedSkus([])
    setMetafields({})
    setChecklist({})
    setEcommerceImages([])
    setLogisticsImageFiles([])
    setLogisticsImageUrls([])
    setImagesToDelete([])
    setCertificates([])
    setCertificateFiles([])
    setCertificateUrlsToDelete([])
    setPreviewCertificate(null)
    setAiImageSource('logistics')
    setAiPrompts([createAiPromptEntry('')])
    setAiJobs([])
    setSelectedAiJobId('')
    setAcceptedAiResult(null)
    setSelectedAiSourceImageId('')
    setPrimaryImageDisplayName('')
    setPendingPrimaryImageFilename('')
    setPrimaryImageShopifyUrl('')
  }

  const handleChange = (e) => {
    const { name, value, type, checked } = e.target
    setFormData(prev => ({
      ...prev,
      [name]: type === 'checkbox' ? checked : value
    }))
    markDirty()
  }

  const handleHide = () => {
    if (isDirtyRef.current && product) {
      performAutoSaveRef.current?.()?.catch(console.error)
    }
    variantsSectionRef.current?.flush()
    onHide()
  }

  const handleRestoreDraft = () => {
    if (!pendingDraftRestore) return
    const d = pendingDraftRestore
    setFormData({
      sku: d.sku || '',
      title: d.title || '',
      brand: d.brand || '',
      categorie: d.categorie || '',
      pa: d.pa != null ? String(d.pa) : '',
      stock: d.stock ?? 0,
      weight: d.weight != null ? String(d.weight) : '',
      length: d.length != null ? String(d.length) : '',
      width: d.width != null ? String(d.width) : '',
      height: d.height != null ? String(d.height) : '',
      measurement: d.measurement || '',
      is_dangerous: !!d.is_dangerous,
      is_dropshipping: !!d.is_dropshipping,
      is_clearance: !!d.is_clearance,
      desc_shopify: d.desc_shopify || '',
      desc_html: d.desc_html || '',
      batchcode: d.batchcode || '',
    })
    setTitleMktpVariants(Array.isArray(d.title_MKTP_variants) ? d.title_MKTP_variants : [])
    if (d.channels) setChannels(d.channels)
    if (d.channel_images) setChannelImages(d.channel_images)
    if (Array.isArray(d.barcode)) setBarcodes(d.barcode)
    if (d.metafields) setMetafields(d.metafields)
    if (d.checklist) setChecklist(d.checklist)
    if (Array.isArray(d.certificates)) setCertificates(d.certificates)
    if (Array.isArray(d.real_img_link)) setLogisticsImageUrls(d.real_img_link)
    if (Array.isArray(d.ecommerce_images)) setEcommerceImages(d.ecommerce_images)
    setPendingDraftRestore(null)
    markDirty()
  }

  const handleDismissDraft = () => {
    const sku = (formData.sku || product?.sku || '').trim()
    if (sku) {
      try { localStorage.removeItem(`product_draft_${sku}`) } catch (e) {}
    }
    setPendingDraftRestore(null)
  }

  const getFilenameParts = (imageUrl) => {
    if (!imageUrl) {
      return { fullName: '', name: '', extension: '' }
    }

    const fullName = imageUrl.split('?')[0].split('/').pop() || ''
    const lastDotIndex = fullName.lastIndexOf('.')

    if (lastDotIndex === -1) {
      return { fullName, name: fullName, extension: '' }
    }

    return {
      fullName,
      name: fullName.substring(0, lastDotIndex),
      extension: fullName.substring(lastDotIndex),
    }
  }

  const primaryImageFilename = getFilenameParts(
    pendingPrimaryImageFilename || primaryImageDisplayName || primaryImageUrl
  )

  const handleOpenImageNameModal = () => {
    if (!primaryImageUrl) {
      showToast('No e-commerce image available to rename', 'warning')
      return
    }

    setImageNameInput(primaryImageFilename.name)
    setImageNameExtension(primaryImageFilename.extension)
    setShowImageNameModal(true)
  }

  const handleRenameImage = async () => {
    if (!primaryImageUrl) {
      showToast('No e-commerce image available to rename', 'warning')
      return
    }

    const trimmedImageName = imageNameInput.trim()
    if (!trimmedImageName) {
      showToast('Image name is required', 'warning')
      return
    }

    setPendingPrimaryImageFilename(`${trimmedImageName}${imageNameExtension}`)
    setShowImageNameModal(false)
  }

  useEffect(() => {
    let isCurrentRequest = true

    const loadVariantProducts = async () => {
      if (!product || variantSkus.length === 0) {
        setVariantProducts([])
        setLoadingVariants(false)
        return
      }

      setLoadingVariants(true)
      try {
        const results = await Promise.all(
          variantSkus.map(async (sku) => {
            try {
              const variantProduct = await apiClient.getProduct(
                sku,
                { lang: editLocale }
              )
              return {
                sku,
                title: variantProduct.title || sku,
                measurement: variantProduct.measurement || '',
              }
            } catch (error) {
              return {
                sku,
                title: sku,
                measurement: '',
                missing: true,
              }
            }
          })
        )
        if (!isCurrentRequest) {
          return
        }
        setVariantProducts(results)
      } finally {
        if (isCurrentRequest) {
          setLoadingVariants(false)
        }
      }
    }

    loadVariantProducts()

    return () => {
      isCurrentRequest = false
    }
  }, [product, variantSkus, editLocale])

  const resetVariantEditor = () => {
    setVariantSkuInput('')
    setEditingVariantIndex(null)
  }

  const handleSaveVariantSku = async () => {
    const nextSku = variantSkuInput.trim()
    if (!nextSku) {
      showToast('Variant SKU is required', 'warning')
      return
    }

    if (nextSku === formData.sku) {
      showToast('A product cannot be a variant of itself', 'warning')
      return
    }

    if (
      variantSkus.some((sku, index) => sku === nextSku && index !== editingVariantIndex)
    ) {
      showToast('This variant SKU is already added', 'warning')
      return
    }

    try {
      const variantProduct = await apiClient.getProduct(
        nextSku,
        { lang: editLocale }
      )
      setVariantSkus((prev) => {
        const nextVariantSkus = [...prev]
        if (editingVariantIndex !== null) {
          nextVariantSkus[editingVariantIndex] = nextSku
        } else {
          nextVariantSkus.push(nextSku)
        }
        return nextVariantSkus
      })

      setVariantProducts((prev) => {
        const nextVariantProducts = [...prev]
        const nextVariantProduct = {
          sku: nextSku,
          title: variantProduct.title || nextSku,
          measurement: variantProduct.measurement || '',
        }

        if (editingVariantIndex !== null) {
          nextVariantProducts[editingVariantIndex] = nextVariantProduct
        } else {
          nextVariantProducts.push(nextVariantProduct)
        }
        return nextVariantProducts
      })

      resetVariantEditor()
    } catch (error) {
      showToast(error.message || 'Variant SKU was not found', 'error')
    }
  }

  const handleEditVariantSku = (index) => {
    setEditingVariantIndex(index)
    setVariantSkuInput(variantSkus[index] || '')
  }

  const handleDeleteVariantSku = (index) => {
    setVariantSkus((prev) => prev.filter((_, currentIndex) => currentIndex !== index))
    setVariantProducts((prev) => prev.filter((_, currentIndex) => currentIndex !== index))
    if (editingVariantIndex === index) {
      resetVariantEditor()
    } else if (editingVariantIndex !== null && editingVariantIndex > index) {
      setEditingVariantIndex(editingVariantIndex - 1)
    }
  }

  const handleOpenVariantProduct = (sku) => {
    if (onNavigateToProduct) {
      onNavigateToProduct(sku)
      return
    }
    loadProductData({ sku })
  }

  // Host-family members (product_families collection) keep their siblings in the family doc, not
  // in their own product_variants — so load the family and show the other members here.
  useEffect(() => {
    const currentSku = product?.sku || formData.sku
    if (!show || !productFamilyId) {
      setFamilyMembers([])
      return
    }
    let cancelled = false
    setLoadingFamilyMembers(true)
    ;(async () => {
      try {
        const family = await apiClient.getProductFamily(productFamilyId)
        const skus = (family?.member_skus || []).filter((s) => s !== currentSku)
        const fetched = await Promise.all(skus.map((s) => apiClient.getProduct(s).catch(() => null)))
        if (!cancelled) setFamilyMembers(fetched.filter(Boolean))
      } catch (error) {
        console.warn('Failed to load family members:', error)
        if (!cancelled) setFamilyMembers([])
      } finally {
        if (!cancelled) setLoadingFamilyMembers(false)
      }
    })()
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [show, productFamilyId, product?.sku])

  // Debounced search for the "Combine into one product" picker — same closeness ranking as
  // ProductVariantsSection's own add-existing-product combobox, simplified inline here since
  // this flow only needs to find a candidate and hand it straight to combineProductsIntoFamily.
  useEffect(() => {
    const query = combineSearchQuery.trim()
    if (!query) {
      setCombineSearchResults([])
      setCombineSearching(false)
      return
    }
    setCombineSearching(true)
    clearTimeout(combineSearchDebounceRef.current)
    combineSearchDebounceRef.current = setTimeout(async () => {
      try {
        const response = await apiClient.getProducts({ search: query, page: 1, per_page: 20 })
        const currentSku = formData.sku || product?.sku
        const candidates = (response?.products || []).filter((p) => (
          !p.is_family && !p.family_id && p.sku !== currentSku
        ))
        setCombineSearchResults(candidates.slice(0, 8))
      } catch (error) {
        console.warn('Product search failed:', error)
        setCombineSearchResults([])
      } finally {
        setCombineSearching(false)
      }
    }, 300)
    return () => clearTimeout(combineSearchDebounceRef.current)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [combineSearchQuery])

  const handleCombineSelect = async (otherProduct) => {
    const primarySku = formData.sku || product?.sku
    if (!primarySku) {
      return
    }
    try {
      setCombiningProduct(true)
      await apiClient.combineProductsIntoFamily(primarySku, [otherProduct.sku])
      apiClient.clearCache()
      showToast(`Combined with ${otherProduct.title || otherProduct.sku}`, 'success')
      setShowCombinePicker(false)
      setCombineSearchQuery('')
      setCombineSearchResults([])
      if (onSave) {
        onSave()
      }
      handleHide()
    } catch (error) {
      showToast(error.message || `Failed to combine with ${otherProduct.sku}`, 'error')
    } finally {
      setCombiningProduct(false)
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

  const blobToBase64 = (blob) => {
    return new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(reader.result)
      reader.onerror = reject
      reader.readAsDataURL(blob)
    })
  }

  const isCertificateImage = (certificate) => {
    return certificate?.content_type?.startsWith('image/')
  }

  const isCertificatePdf = (certificate) => {
    return certificate?.content_type === 'application/pdf'
  }

  const formatCertificatePayload = async (pendingCertificates) => {
    return Promise.all(
      pendingCertificates.map(async ({ file, displayName }) => ({
        filename: file.name,
        file_data: await fileToBase64(file),
        content_type: file.type || 'application/octet-stream',
        display_name: displayName?.trim() || file.name,
      }))
    )
  }

  const handleCertificatesSelected = (event) => {
    const selectedFiles = Array.from(event.target.files || [])
    if (selectedFiles.length === 0) {
      return
    }

    const invalidFile = selectedFiles.find((file) => {
      return file.type !== 'application/pdf' && !file.type.startsWith('image/')
    })

    if (invalidFile) {
      showToast('Certificates must be PDF or image files', 'error')
      event.target.value = ''
      return
    }

    const pendingCertificates = selectedFiles.map((file) => ({
      file,
      displayName: '',
    }))
    setCertificateFiles((prev) => [...prev, ...pendingCertificates])
    event.target.value = ''
    markDirty()
  }

  const handleRemovePendingCertificate = (fileIndex) => {
    setCertificateFiles((prev) => prev.filter((_, index) => index !== fileIndex))
    markDirty()
  }

  const handlePendingCertificateNameChange = (fileIndex, nextValue) => {
    setCertificateFiles((prev) => prev.map((entry, index) => (
      index === fileIndex
        ? { ...entry, displayName: nextValue }
        : entry
    )))
    markDirty()
  }

  const handleRemoveCertificate = (certificateUrl) => {
    setCertificates((prev) =>
      prev.filter((certificate) => certificate.url !== certificateUrl)
    )
    setCertificateUrlsToDelete((prev) => {
      if (prev.includes(certificateUrl)) {
        return prev
      }
      return [...prev, certificateUrl]
    })
    markDirty()

    if (previewCertificate?.url === certificateUrl) {
      setPreviewCertificate(null)
    }
  }

  const handleOpenCertificate = (certificate) => {
    if (isCertificatePdf(certificate)) {
      window.open(certificate.url, '_blank', 'noopener,noreferrer')
      return
    }

    if (isCertificateImage(certificate)) {
      setPreviewCertificate(certificate)
    }
  }

  const getAiSourceImages = () => {
    if (aiImageSource === 'ecommerce') {
      return ecommerceImages.map((image, index) => ({
        id: `ecommerce-url-${index}`,
        type: 'url',
        url: image.url,
        previewUrl: image.url,
        label: `E-commerce ${index + 1}`,
      }))
    }

    return [
      ...logisticsImageUrls.map((url, index) => ({
        id: `logistics-url-${index}`,
        type: 'url',
        url,
        previewUrl: url,
        label: `Logistics ${index + 1}`,
      })),
      ...logisticsImageFilePreviews.map((preview) => ({
        id: preview.id,
        type: 'file',
        file: preview.file,
        previewUrl: preview.previewUrl,
        label: preview.label,
      })),
    ]
  }

  const getSelectedAiSourceBase64 = async () => {
    const selectedSource = getAiSourceImages().find((image) => image.id === selectedAiSourceImageId)
    if (!selectedSource) {
      return null
    }

    if (selectedSource.type === 'file') {
      return fileToBase64(selectedSource.file)
    }

    const response = await apiClient.getAISourceBase64(selectedSource.url)
    return response.image_base64
  }

  const resetAiSourceSelection = () => {
    setSelectedAiSourceImageId('')
  }

  const loadAiJobs = ({ preserveSelection = true, silent = false, productKeyOverride = '' } = {}) => {
    const effectiveProductKey = resolveAiJobsProductKey(productKeyOverride)
    if (!effectiveProductKey) {
      setAiJobs([])
      setSelectedAiJobId('')
      setLoadingAiJobs(false)
      return Promise.resolve()
    }

    return (async () => {
    const requestId = aiJobsRequestRef.current + 1
    aiJobsRequestRef.current = requestId
    const cached = readAiJobsCache(effectiveProductKey)

    try {
      if (cached?.jobs?.length) {
        setAiJobs(cached.jobs)
        if (
          !preserveSelection ||
          !selectedAiJobId ||
          !cached.jobs.some((job) => job.id === selectedAiJobId)
        ) {
          setSelectedAiJobId(cached.jobs[0]?.id || '')
        }
      }

      if (!silent && !cached?.jobs?.length) {
        setLoadingAiJobs(true)
      }
      const response = await apiClient.getAiImageJobs(
        { product_sku: effectiveProductKey }
      )
      if (requestId !== aiJobsRequestRef.current) {
        return
      }
      const jobs = response?.jobs || []
      writeAiJobsCache(effectiveProductKey, jobs)
      setAiJobs(jobs)
      if (jobs.length === 0) {
        setSelectedAiJobId('')
        return
      }

      if (preserveSelection && selectedAiJobId && jobs.some((job) => job.id === selectedAiJobId)) {
        return
      }

      setSelectedAiJobId(jobs[0].id)
    } catch (error) {
      console.error('Failed to load AI jobs:', error)
      if (!cached?.jobs?.length) {
        showToast(error.message || 'Failed to load AI image jobs', 'error')
      }
    } finally {
      if (!silent && requestId === aiJobsRequestRef.current) {
        setLoadingAiJobs(false)
      }
    }
    })()
  }

  const handleAddAiPrompt = () => {
    setAiPrompts((prev) => [...prev, createAiPromptEntry('')])
  }

  const handleUpdateAiPrompt = (id, value) => {
    setAiPrompts((prev) => prev.map((prompt) => (
      prompt.id === id ? { ...prompt, value } : prompt
    )))
  }

  const handleRemoveAiPrompt = (id) => {
    setAiPrompts((prev) => {
      if (prev.length === 1) {
        return [createAiPromptEntry('')]
      }
      return prev.filter((prompt) => prompt.id !== id)
    })
  }

  const handleQueueAiImages = async () => {
    try {
      const sourceImageBase64 = await getSelectedAiSourceBase64()
      if (!sourceImageBase64) {
        showToast('Select a source image first', 'warning')
        return
      }

      const promptValues = aiPrompts
        .map((prompt) => prompt.value.trim())
        .filter(Boolean)

      if (promptValues.length === 0) {
        showToast('Add at least one prompt before queuing the batch', 'warning')
        return
      }

      setAiSubmittingJob(true)
      setAcceptedAiResult(null)
      showLoading('Queueing AI image batch...')

      const job = await apiClient.createAiImageJob({
        image_base64: sourceImageBase64,
        prompts: promptValues,
        image_source: aiImageSource,
        product_sku: product?.sku || product?.id || undefined,
      })

      const updatedJobs = [job, ...aiJobs.filter((existingJob) => existingJob.id !== job.id)]
      setAiJobs(updatedJobs)
      writeAiJobsCache(resolveAiJobsProductKey(), updatedJobs)
      setSelectedAiJobId(job.id)
      showToast('AI image batch queued successfully', 'success')
    } catch (error) {
      console.error('Failed to queue AI image batch:', error)
      showToast(error.message || 'Failed to queue AI image batch', 'error')
    } finally {
      setAiSubmittingJob(false)
      hideLoading()
    }
  }

  const handleRefreshAiJobs = async () => {
    await loadAiJobs()
  }

  const handleAnalyzeLogisticsImages = async () => {
    if (!logisticsImageUrls.length) return
    if (logisticsAnalysisText && !window.confirm('A result already exists. Re-scan and overwrite?')) return
    try {
      setLogisticsAnalysisLoading(true)
      const result = await apiClient.analyzeLogisticsImages(logisticsImageUrls, product?.sku || null)
      setLogisticsAnalysisText(result.formatted_text)
    } catch (error) {
      showToast(error.message || 'Failed to analyze logistics images', 'error')
    } finally {
      setLogisticsAnalysisLoading(false)
    }
  }

  const handleSelectAiJob = (jobId) => {
    setSelectedAiJobId((prev) => (prev === jobId ? '' : jobId))
  }

  const handleRunDueAiJobs = async () => {
    try {
      setAiProcessingDueJobs(true)
      const response = await apiClient.processDueAiImageJobs()
      await loadAiJobs()
      const queuedJobs = response?.queued_jobs ?? 0
      showToast(
        queuedJobs > 0
          ? `Submitted ${queuedJobs} AI job${queuedJobs === 1 ? '' : 's'} for background processing`
          : 'No queued AI jobs to process',
        'success'
      )
    } catch (error) {
      console.error('Failed to process due AI jobs:', error)
      showToast(error.message || 'Failed to process due AI jobs', 'error')
    } finally {
      setAiProcessingDueJobs(false)
    }
  }

  const handleCancelAiJob = async () => {
    if (!currentAiJob) {
      return
    }

    try {
      setAiCancellingJobId(currentAiJob.id)
      showLoading('Cancelling AI job...')
      const cancelledJob = await apiClient.cancelAiImageJob(currentAiJob.id)
      const updatedJobs = aiJobs.map((job) => (
        job.id === cancelledJob.id ? cancelledJob : job
      ))
      setAiJobs(updatedJobs)
      writeAiJobsCache(resolveAiJobsProductKey(), updatedJobs)
      showToast('AI image job cancelled', 'success')
    } catch (error) {
      console.error('Failed to cancel AI image job:', error)
      showToast(error.message || 'Failed to cancel AI image job', 'error')
    } finally {
      setAiCancellingJobId('')
      hideLoading()
    }
  }

  const handleDeleteAiJob = async () => {
    if (!currentAiJob || !canDeleteAiJob(currentAiJob)) {
      return
    }

    try {
      setAiDeletingJobId(currentAiJob.id)
      showLoading('Deleting AI job...')
      await apiClient.deleteAiImageJob(currentAiJob.id)
      setAiJobs((prev) => {
        const updatedJobs = prev.filter((job) => job.id !== currentAiJob.id)
        writeAiJobsCache(resolveAiJobsProductKey(), updatedJobs)
        return updatedJobs
      })
      setSelectedAiJobId('')
      if (acceptedAiResult?.jobId === currentAiJob.id) {
        setAcceptedAiResult(null)
      }
      showToast('AI image job deleted', 'success')
    } catch (error) {
      console.error('Failed to delete AI image job:', error)
      showToast(error.message || 'Failed to delete AI image job', 'error')
    } finally {
      setAiDeletingJobId('')
      hideLoading()
    }
  }

  const handleAcceptAiResult = (result, promptText) => {
    if (!currentAiJob || !result.storage_url) {
      return
    }

    const imageUrl = result.storage_url
    const altText = `${promptText} (${result.model_name})`

    setAcceptedAiResult({
      url: imageUrl,
      alt_text: altText,
      label: result.model_name,
      jobId: currentAiJob.id,
      resultId: result.id,
    })

    setEcommerceImages((prev) => {
      const filtered = prev.filter((img) => img.url !== imageUrl)
      return [{ url: imageUrl, alt_text: altText }, ...filtered]
    })

    scheduleAutoSave()
    showToast('AI image added to e-commerce images', 'success')
  }

  const handleRejectAiResult = async (result) => {
    if (!currentAiJob) {
      return
    }

    try {
      setAiRejectingResultId(result.id)
      const updatedJob = await apiClient.rejectAiImageJobResult(currentAiJob.id, result.id)

      if (isAiJobFullyRejected(updatedJob)) {
        await apiClient.deleteAiImageJob(updatedJob.id)
        const updatedJobs = aiJobs.filter((job) => job.id !== updatedJob.id)
        setAiJobs(updatedJobs)
        writeAiJobsCache(resolveAiJobsProductKey(), updatedJobs)
        if (selectedAiJobId === updatedJob.id) {
          setSelectedAiJobId('')
        }
        if (acceptedAiResult?.jobId === updatedJob.id) {
          setAcceptedAiResult(null)
        }
        showToast('All AI renders were rejected, so the job was deleted', 'success')
        return
      }

      const updatedJobs = aiJobs.map((job) => (
        job.id === updatedJob.id ? updatedJob : job
      ))
      setAiJobs(updatedJobs)
      writeAiJobsCache(resolveAiJobsProductKey(), updatedJobs)
      if (acceptedAiResult?.resultId === result.id) {
        setAcceptedAiResult(null)
      }
      showToast('AI render rejected', 'success')
    } catch (error) {
      console.error('Failed to reject AI image result:', error)
      showToast(error.message || 'Failed to reject AI render', 'error')
    } finally {
      setAiRejectingResultId('')
    }
  }

  const handleDownloadAiImage = async (resultId, modelName) => {
    try {
      const response = await fetch(
        `${apiClient.baseUrl}/images/ai-jobs/results/${resultId}/download`,
        { headers: { 'Authorization': `Bearer ${apiClient.token}` } }
      )
      if (!response.ok) throw new Error('Download failed')
      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `ai-render-${modelName.replace(/\s+/g, '-').toLowerCase()}.webp`
      a.click()
      URL.revokeObjectURL(url)
    } catch (error) {
      console.error('Failed to download AI image:', error)
      showToast('Failed to download image', 'error')
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    clearInterval(autoSaveIntervalRef.current)
    autoSaveIntervalRef.current = null
    setLoading(true)

    try {
      if (product) {
        // EXISTING PRODUCT: Full update
        const sku = formData.sku
        if (!sku) {
          showToast('SKU is required', 'error')
          return
        }

        const editWeightStr = String(formData.weight ?? '').trim()
        const editWeightNum = parseFloat(editWeightStr)

        const pollRenameSyncStatus = async (taskId) => {
          const maxAttempts = 30

          for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
            await new Promise((resolve) => setTimeout(resolve, 2000))

            try {
              const syncStatus = await apiClient.getImageRenameSyncStatus(taskId)
              if (syncStatus.status === 'completed') {
                return
              }

              if (syncStatus.status === 'failed') {
                const errorDetails = syncStatus.errors?.length
                  ? syncStatus.errors.join('; ')
                  : 'Background sync failed'
                showToast(`Image rename sync failed: ${errorDetails}`, 'error')
                return
              }
            } catch (statusError) {
              console.error('Failed to get image rename sync status:', statusError)
              showToast(
                statusError.message || 'Failed to verify image rename sync status',
                'error'
              )
              return
            }
          }
        }

        // E-commerce images are managed via EcommerceImagesModal
        // picture_url is set to first image URL for backward compatibility
        // ecommerce_images contains ALL images (including first) with alt_text
        const nextEcommerceImages = [...ecommerceImages]
        let renameSyncTaskId = null

        if (
          pendingPrimaryImageFilename &&
          primaryImageUrl &&
          pendingPrimaryImageFilename !== primaryImageDisplayName
        ) {
          const renameResponse = await apiClient.updateImageByUrl({
            image_url: primaryImageUrl,
            filename: pendingPrimaryImageFilename,
            product_sku: sku,
          })

          apiClient.clearCache()
          setPrimaryImageDisplayName(renameResponse?.filename || pendingPrimaryImageFilename)
          setPendingPrimaryImageFilename('')
          setPrimaryImageShopifyUrl(renameResponse?.shopify_url || '')
          renameSyncTaskId = renameResponse?.sync_task_id || null

          if (renameResponse?.url && nextEcommerceImages.length > 0) {
            nextEcommerceImages[0] = {
              ...nextEcommerceImages[0],
              url: renameResponse.shopify_url || renameResponse.url,
            }
          }
        }

        const picture_url = nextEcommerceImages.length > 0 ? nextEcommerceImages[0].url : null
        const all_images = nextEcommerceImages.map((img) => img.url).filter(Boolean)
        const ecommerce_images = nextEcommerceImages

        let real_img_link = [...logisticsImageUrls]
        if (logisticsImageFiles.length > 0) {
          showLoading('Uploading logistics images...')
          const base64LogisticsImages = await Promise.all(
            logisticsImageFiles.map(file => fileToBase64(file))
          )
          const uploadResponse = await apiClient.uploadProductGalleryImages(
            sku,
            base64LogisticsImages
          )
          if (uploadResponse?.uploaded_urls) {
            real_img_link = [...real_img_link, ...uploadResponse.uploaded_urls]
          }
        }

        let finalCertificates = [...certificates]
        if (certificateFiles.length > 0) {
          const certificatePayload = await formatCertificatePayload(certificateFiles)
          const uploadResponse = await apiClient.uploadProductCertificates(
            sku,
            certificatePayload
          )
          if (uploadResponse?.uploaded_files) {
            finalCertificates = [...finalCertificates, ...uploadResponse.uploaded_files]
          }
        }

        if (imagesToDelete.length > 0) {
          try {
            await apiClient.deleteProductImages(sku, imagesToDelete)
          } catch (error) {
            console.warn('Failed to delete some images:', error)
          }
        }

        if (certificateUrlsToDelete.length > 0) {
          try {
            await apiClient.deleteProductCertificates(sku, certificateUrlsToDelete)
          } catch (error) {
            console.warn('Failed to delete some certificates:', error)
          }
        }

        const filteredEcommerceImages = ecommerce_images.filter(
          (img) => !imagesToDelete.includes(img.url)
        )
        real_img_link = real_img_link.filter(url => !imagesToDelete.includes(url))
        finalCertificates = finalCertificates.filter(
          (certificate) => !certificateUrlsToDelete.includes(certificate.url)
        )

        const finalPictureUrl = filteredEcommerceImages.length > 0 ? filteredEcommerceImages[0].url : null
        const finalAllImages = filteredEcommerceImages.map((img) => img.url).filter(Boolean)
        const finalEcommerceImages = filteredEcommerceImages

        commitLocaleDraft(editLocale)
        const localizedByLang = { ...localeDraftsRef.current }
        const activeLocalized = localizedByLang[editLocale] || {
          title: formData.title,
          desc_shopify: formData.desc_shopify,
          desc_html: formData.desc_html,
          title_MKTP_variants: titleMktpVariants,
        }

        const productData = {
          ...formData,
          title: activeLocalized.title,
          desc_shopify: activeLocalized.desc_shopify,
          desc_html: activeLocalized.desc_html,
          title_MKTP_variants: (activeLocalized.title_MKTP_variants || titleMktpVariants).filter(
            (v) => String(v).trim() !== ''
          ),
          pa: formData.pa ? parseFloat(formData.pa) : null,
          stock: parseInt(formData.stock) || 0,
          weight: editWeightNum,
          length: formData.length ? parseFloat(formData.length) : null,
          width: formData.width ? parseFloat(formData.width) : null,
          height: formData.height ? parseFloat(formData.height) : null,
          channels,
          channel_images: Object.fromEntries(Object.entries(channelImages).filter(([, v]) => Array.isArray(v) && v.length > 0)),
          picture_url: finalPictureUrl,
          all_images: finalAllImages,
          ecommerce_images: finalEcommerceImages,
          real_img_link,
          certificates: finalCertificates,
          barcode: barcodes,
          metafields,
          checklist,
          lang: editLocale,
          has_variants: hasVariants,
          product_variants: hasVariants
            ? productVariants.map((variant) => ({
                ...variant,
                stock: parseInt(variant.stock, 10) || 0,
                price_override: variant.price_override === '' || variant.price_override == null
                  ? null
                  : parseFloat(variant.price_override),
                weight: variant.weight === '' || variant.weight == null
                  ? null
                  : parseFloat(variant.weight),
              }))
            : [],
        }

        await apiClient.updateProduct(sku, productData)

        const otherLocales = Object.keys(localizedByLang).filter((lang) => lang !== editLocale)
        for (const lang of otherLocales) {
          const loc = localizedByLang[lang]
          if (!loc) {
            continue
          }
          await apiClient.updateProduct(sku, {
            lang,
            title: loc.title,
            desc_shopify: loc.desc_shopify,
            desc_html: loc.desc_html,
            title_MKTP_variants: (loc.title_MKTP_variants || []).filter(
              (v) => String(v).trim() !== ''
            ),
          })
        }
        showToast('Product updated successfully', 'success')
        if (renameSyncTaskId) {
          void pollRenameSyncStatus(renameSyncTaskId)
        }
      } else {
        // NEW PRODUCT: barcode, dimensions, and logistics images
        if (!singleBarcode.trim()) {
          showToast('Barcode is required for new products', 'error')
          return
        }

        const newWeightStr = String(formData.weight ?? '').trim()
        const newMeasurementStr = String(formData.measurement ?? '').trim()
        const hasNewWeight = newWeightStr !== ''
        const hasNewMeasurement = newMeasurementStr !== ''

        if (!hasNewWeight && !hasNewMeasurement) {
          showToast('Weight or measurement is required for new products', 'error')
          return
        }

        let newWeightNum = null
        if (hasNewWeight) {
          newWeightNum = parseFloat(newWeightStr)
          if (Number.isNaN(newWeightNum) || newWeightNum < 0) {
            showToast('Weight must be a valid number (grams, 0 or greater)', 'error')
            return
          }
        }

        const productData = {
          barcode: singleBarcode.trim(),
          weight: newWeightNum,
          length: formData.length ? parseFloat(formData.length) : null,
          width: formData.width ? parseFloat(formData.width) : null,
          height: formData.height ? parseFloat(formData.height) : null,
          measurement: hasNewMeasurement ? newMeasurementStr : null,
        }

        if (logisticsImageUrls.length > 0) {
          productData.real_img_link = [...logisticsImageUrls]
        }

        // Create product first to get SKU
        const createdProduct = await apiClient.createProduct(productData)
        const newSku = createdProduct?.sku || createdProduct?.id
        let finalLogisticsImageUrls = [...(productData.real_img_link || [])]
        let finalCertificates = []

        if (!newSku) {
          showToast('Product created but SKU not found. Images may not be uploaded.', 'warning')
        }

        if (logisticsImageFiles.length > 0 && newSku) {
          showLoading('Uploading logistics images...')
          try {
            const base64LogisticsImages = await Promise.all(
              logisticsImageFiles.map(file => fileToBase64(file))
            )
            const uploadResponse = await apiClient.uploadProductGalleryImages(newSku, base64LogisticsImages)
            if (uploadResponse?.uploaded_urls && uploadResponse.uploaded_urls.length > 0) {
              finalLogisticsImageUrls = [...finalLogisticsImageUrls, ...uploadResponse.uploaded_urls]
            }
          } catch (imageError) {
            console.error('Failed to upload logistics images:', imageError)
            showToast('Product created but failed to upload some logistics images', 'warning')
          }
        }

        const postCreateUpdate = {}
        if (finalLogisticsImageUrls.length > 0) {
          postCreateUpdate.real_img_link = finalLogisticsImageUrls
        }

        if (acceptedAiResult?.url && newSku) {
          postCreateUpdate.picture_url = acceptedAiResult.url
          postCreateUpdate.all_images = [acceptedAiResult.url]
          postCreateUpdate.ecommerce_images = [
            { url: acceptedAiResult.url, alt_text: acceptedAiResult.alt_text || `${acceptedAiResult.label} e-commerce image` },
          ]
        }

        if (certificateFiles.length > 0 && newSku) {
          try {
            const certificatePayload = await formatCertificatePayload(certificateFiles)
            const uploadResponse = await apiClient.uploadProductCertificates(
              newSku,
              certificatePayload
            )
            if (uploadResponse?.uploaded_files) {
              finalCertificates = uploadResponse.uploaded_files
            }
          } catch (certificateError) {
            console.error('Failed to upload certificates:', certificateError)
            showToast('Product created but failed to upload some certificates', 'warning')
          }
        }

        if (finalCertificates.length > 0) {
          postCreateUpdate.certificates = finalCertificates
        }

        if (newSku && Object.keys(postCreateUpdate).length > 0) {
          await apiClient.updateProduct(newSku, postCreateUpdate)
        }

        showToast('Product created successfully', 'success')
      }

      // Clear cache to ensure fresh data and images on next load
      apiClient.clearCache()
      
      onSave()
      onHide()
    } catch (error) {
      console.error('Failed to save product:', error)
      showToast(error.message || 'Failed to save product', 'error')
    } finally {
      setLoading(false)
      hideLoading()
    }
  }

  const handleEnhanceDescription = async (enhancementType = 'plain_text') => {
    if (!product) {
      showToast('Please save the product first before enhancing the description', 'warning')
      return
    }

    const isHtml = enhancementType === 'html'
    const setLoadingState = isHtml ? setEnhancingHtml : setEnhancingPlainText

    try {
      const descLabel = isHtml ? 'HTML description' : 'plain text description'
      setLoadingState(true)
      const response = await apiClient.enhanceProductDescription(
        product.sku || product.id,
        enhancementType,
        editLocale
      )
      if (response.enhanced_description) {
        const fieldToUpdate = isHtml ? 'desc_html' : 'desc_shopify'
        setFormData(prev => ({ ...prev, [fieldToUpdate]: response.enhanced_description }))
        showToast(`${descLabel.charAt(0).toUpperCase() + descLabel.slice(1)} enhanced successfully`, 'success')
      } else {
        showToast('No enhancement was applied', 'info')
      }
    } catch (error) {
      console.error('Failed to enhance description:', error)
      showToast(error.message || 'Failed to enhance description', 'error')
    } finally {
      setLoadingState(false)
    }
  }

  const handleGetCurrentTranslation = async () => {
    if (!product) {
      showToast('Please save the product first', 'warning')
      return
    }

    if (!targetLanguage) {
      showToast('Please select a target language', 'warning')
      return
    }

    try {
      showToast('Loading translation…', 'info')
      const translatedProduct = await apiClient.getProduct(product.sku || product.id, { lang: targetLanguage })
      
      setFormData(prev => ({
        ...prev,
        title: translatedProduct.title || prev.title,
        desc_shopify: translatedProduct.desc_shopify || prev.desc_shopify,
        desc_html: translatedProduct.desc_html || prev.desc_html,
      }))
      if (translatedProduct.title_MKTP_variants) {
        setTitleMktpVariants(translatedProduct.title_MKTP_variants)
      }
      
      showToast(`Loaded ${languageNames[targetLanguage] || targetLanguage}`, 'success')
    } catch (error) {
      console.error('Failed to get translation:', error)
      showToast(error.message || 'Failed to get translation', 'error')
    }
  }

  const handleTranslateWithAI = async () => {
    if (!product) {
      showToast('Please save the product first before translating', 'warning')
      return
    }

    if (!sourceLanguage || !targetLanguage) {
      showToast('Please select both source and target languages', 'warning')
      return
    }

    try {
      showToast('Translating…', 'info')
      const sku = product.sku || product.id
      const response = await apiClient.translateWithAI(sku, sourceLanguage, targetLanguage)
      
      if (response.translated_title || response.translated_title_MKTP_variants || response.translated_shopify_description || response.translated_html_description) {
        const nextTitle = response.translated_title || formData.title
        const nextDescShopify = response.translated_shopify_description || formData.desc_shopify
        const nextDescHtml = response.translated_html_description || formData.desc_html
        const nextMktp = Array.isArray(response.translated_title_MKTP_variants)
          ? response.translated_title_MKTP_variants
          : titleMktpVariants
        setFormData((prev) => ({
          ...prev,
          title: nextTitle,
          desc_shopify: nextDescShopify,
          desc_html: nextDescHtml,
        }))
        setTitleMktpVariants(nextMktp)
        localeDraftsRef.current[targetLanguage] = {
          title: nextTitle,
          desc_shopify: nextDescShopify,
          desc_html: nextDescHtml,
          title_MKTP_variants: nextMktp,
        }
        await apiClient.updateProduct(sku, {
          lang: targetLanguage,
          title: nextTitle,
          desc_shopify: nextDescShopify,
          desc_html: nextDescHtml,
          title_MKTP_variants: nextMktp.filter((v) => String(v).trim() !== ''),
        })
        apiClient.clearCache()
        showToast('Saved', 'success')
      } else {
        showToast('No translation was applied to the product', 'info')
      }
    } catch (error) {
      console.error('Failed to translate product with AI:', error)
      showToast(error.message || 'Failed to translate product with AI', 'error')
    }
  }

  const filteredBrands = availableBrands.filter(brand =>
    brand.name?.toLowerCase().includes(brandSearchTerm.toLowerCase())
  )

  const checkImageDimensions = (url) => {
    return new Promise((resolve) => {
      const img = new Image()
      img.onload = () => {
        resolve(img.width === 1200 && img.height === 1200)
      }
      img.onerror = () => {
        resolve(false)
      }
      img.src = apiClient.addCacheBuster(url)
    })
  }

  const validateImageDimensions = async (images) => {
    if (!images || images.length === 0) {
      return false
    }

    setValidatingImageDimensions(true)
    try {
      const results = await Promise.all(
        images.map(img => checkImageDimensions(img.url))
      )
      return results.every(result => result === true)
    } catch (error) {
      console.error('Failed to validate image dimensions:', error)
      return false
    } finally {
      setValidatingImageDimensions(false)
    }
  }

  useEffect(() => {
    const validateAndUpdateChecklist = async () => {
      if (ecommerceImages.length > 0 && Object.keys(checklist).length > 0) {
        const isValid = await validateImageDimensions(ecommerceImages)
        setChecklist(prev => ({
          ...prev,
          image_dimensions_1200x1200: isValid
        }))
      }
    }
    validateAndUpdateChecklist()
  }, [ecommerceImages])

  useEffect(() => {
    const sourceImages = getAiSourceImages()
    if (selectedAiSourceImageId && !sourceImages.some((image) => image.id === selectedAiSourceImageId)) {
      setSelectedAiSourceImageId('')
    }
  }, [aiImageSource, selectedAiSourceImageId, logisticsImageUrls, logisticsImageFilePreviews, ecommerceImages])

  useEffect(() => {
    if (!show) {
      return undefined
    }

    const hasActiveJob = aiJobs.some((job) => ['pending', 'submitted', 'partial'].includes(job.status))
    if (!hasActiveJob) {
      return undefined
    }

    const intervalId = window.setInterval(() => {
      void loadAiJobs({ silent: true })
    }, 30000)

    return () => window.clearInterval(intervalId)
  }, [show, product?.sku, product?.id, aiJobs.some((job) => ['pending', 'submitted', 'partial'].includes(job.status))])

  useEffect(() => {
    if (!aiLightboxUrl) return undefined
    const handleWheel = (e) => {
      e.preventDefault()
      const { zoom, panX, panY } = aiLightboxStateRef.current
      const rx = e.clientX - window.innerWidth / 2
      const ry = e.clientY - window.innerHeight / 2
      const newZoom = Math.min(10, Math.max(0.3, zoom * (1 - e.deltaY * 0.001)))
      aiLightboxStateRef.current = {
        zoom: newZoom,
        panX: rx - (rx - panX) * newZoom / zoom,
        panY: ry - (ry - panY) * newZoom / zoom,
      }
      forceAiLightboxUpdate((n) => n + 1)
    }
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        setAiLightboxUrl(null)
        aiLightboxStateRef.current = { zoom: 1, panX: 0, panY: 0 }
      }
    }
    window.addEventListener('wheel', handleWheel, { passive: false })
    window.addEventListener('keydown', handleKeyDown)
    return () => {
      window.removeEventListener('wheel', handleWheel)
      window.removeEventListener('keydown', handleKeyDown)
    }
  }, [aiLightboxUrl])

  const aiSourceImages = getAiSourceImages()
  const renderAiImageSection = () => (
    <>
      {aiLightboxUrl && (() => {
        const { zoom, panX, panY } = aiLightboxStateRef.current
        const isDragging = aiLightboxDragRef.current.active
        const closeLightbox = () => {
          setAiLightboxUrl(null)
          aiLightboxStateRef.current = { zoom: 1, panX: 0, panY: 0 }
        }
        return (
          <div
            onMouseDown={(e) => {
              if (e.button !== 0) return
              aiLightboxDragRef.current = {
                active: true,
                moved: false,
                startX: e.clientX,
                startY: e.clientY,
                startPanX: aiLightboxStateRef.current.panX,
                startPanY: aiLightboxStateRef.current.panY,
              }
              e.preventDefault()
            }}
            onMouseMove={(e) => {
              const drag = aiLightboxDragRef.current
              if (!drag.active) return
              const dx = e.clientX - drag.startX
              const dy = e.clientY - drag.startY
              if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true
              aiLightboxStateRef.current = { ...aiLightboxStateRef.current, panX: drag.startPanX + dx, panY: drag.startPanY + dy }
              forceAiLightboxUpdate((n) => n + 1)
            }}
            onMouseUp={(e) => {
              const drag = aiLightboxDragRef.current
              drag.active = false
              if (!drag.moved && e.target === e.currentTarget) closeLightbox()
            }}
            onMouseLeave={() => { aiLightboxDragRef.current.active = false }}
            style={{
              position: 'fixed',
              inset: 0,
              zIndex: 9999,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              background: 'rgba(0,0,0,0.75)',
              backdropFilter: 'blur(18px)',
              WebkitBackdropFilter: 'blur(18px)',
              cursor: isDragging ? 'grabbing' : 'grab',
              userSelect: 'none',
            }}
          >
            <img
              src={aiLightboxUrl}
              alt="AI render fullscreen"
              draggable={false}
              style={{
                maxWidth: '90vw',
                maxHeight: '90vh',
                objectFit: 'contain',
                transform: `translate(${panX}px, ${panY}px) scale(${zoom})`,
                transformOrigin: 'center center',
                borderRadius: '10px',
                boxShadow: '0 8px 48px rgba(0,0,0,0.6)',
                pointerEvents: 'none',
              }}
            />
            <button
              type="button"
              onClick={closeLightbox}
              style={{
                position: 'absolute',
                top: 18,
                right: 18,
                background: 'rgba(255,255,255,0.15)',
                border: '1px solid rgba(255,255,255,0.25)',
                borderRadius: '50%',
                width: 42,
                height: 42,
                fontSize: 22,
                color: 'white',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                lineHeight: 1,
              }}
            >
              ×
            </button>
            <div
              style={{
                position: 'absolute',
                bottom: 18,
                left: '50%',
                transform: 'translateX(-50%)',
                color: 'rgba(255,255,255,0.5)',
                fontSize: 12,
                pointerEvents: 'none',
                whiteSpace: 'nowrap',
              }}
            >
              Scroll to zoom · Drag to pan · Click outside to close · ESC
            </div>
          </div>
        )
      })()}

      <div className="modal-section-header">AI E-commerce Image</div>

      <Row>
        <Col md={6}>
          <Form.Group className="mb-3">
            <Form.Label>Image Source</Form.Label>
            <Form.Select value={aiImageSource} onChange={(e) => {
              resetAiSourceSelection()
              setAiImageSource(e.target.value)
            }}>
              <option value="logistics">Logistics Photos</option>
              <option value="ecommerce">E-commerce Photos</option>
            </Form.Select>
          </Form.Group>
        </Col>
        <Col md={6}>
          <div className="mb-3">
            <Form.Label className="d-flex justify-content-between align-items-center">
              <span>Prompt List</span>
              <Button type="button" variant="outline-primary" size="sm" onClick={handleAddAiPrompt}>
                Add Prompt
              </Button>
            </Form.Label>
            <div className="d-flex flex-column gap-2">
              {aiPrompts.map((prompt, index) => (
                <div key={prompt.id} className="d-flex gap-2">
                  <Form.Control
                    type="text"
                    value={prompt.value}
                    onChange={(e) => handleUpdateAiPrompt(prompt.id, e.target.value)}
                    placeholder={`Prompt ${index + 1}: premium e-commerce lighting, clean background, realistic shadows`}
                  />
                  <Button
                    type="button"
                    variant="outline-danger"
                    onClick={() => handleRemoveAiPrompt(prompt.id)}
                    disabled={aiPrompts.length === 1}
                  >
                    Remove
                  </Button>
                </div>
              ))}
            </div>
          </div>
        </Col>
      </Row>

      <Form.Group className="mb-3">
        <Form.Label>System Instruction</Form.Label>
        <Form.Control
          as="textarea"
          rows={2}
          value={MOCK_AI_SYSTEM_INSTRUCTION}
          readOnly
          className="bg-light"
        />
      </Form.Group>

      <div className="mb-3">
        <Form.Label>Select Existing Source Image</Form.Label>
        {aiSourceImages.length > 0 ? (
          <div className="d-flex flex-wrap gap-2">
            {aiSourceImages.map((image) => (
              <button
                key={image.id}
                type="button"
                className={`btn p-1 border ${selectedAiSourceImageId === image.id ? 'border-primary' : 'border-secondary-subtle'}`}
                onClick={() => {
                  setSelectedAiSourceImageId(image.id)
                }}
                style={{ background: 'transparent' }}
              >
                <img
                  src={image.previewUrl}
                  alt={image.label}
                  style={{ width: '96px', height: '96px', objectFit: 'cover', borderRadius: '6px' }}
                />
              </button>
            ))}
          </div>
        ) : (
          <Form.Text className="text-muted">
            No existing {aiImageSource === 'logistics' ? 'logistics' : 'e-commerce'} images available yet.
          </Form.Text>
        )}
      </div>

      <div className="d-flex justify-content-end mb-3">
        <Dropdown as={ButtonGroup}>
          <Button type="button" variant="outline-primary" onClick={handleQueueAiImages} disabled={aiSubmittingJob}>
            {aiSubmittingJob ? 'Queueing...' : 'Queue AI Batch'}
          </Button>
          <Dropdown.Toggle type="button" split variant="outline-primary" id="ai-results-options" disabled={aiSubmittingJob || aiProcessingDueJobs} />
          <Dropdown.Menu align="end">
            <Dropdown.Item
              as="button"
              type="button"
              onClick={handleRefreshAiJobs}
            >
              Refresh Jobs
            </Dropdown.Item>
            <Dropdown.Item
              as="button"
              type="button"
              onClick={handleRunDueAiJobs}
              disabled={aiProcessingDueJobs}
            >
              {aiProcessingDueJobs ? 'Submitting...' : 'Process Due Jobs Now'}
            </Dropdown.Item>
          </Dropdown.Menu>
        </Dropdown>
      </div>

      <div className="mb-3">
        <div className="d-flex justify-content-between align-items-center mb-2">
          <Form.Label className="mb-0">Queued Jobs</Form.Label>
          {loadingAiJobs && <Form.Text className="text-muted">Refreshing...</Form.Text>}
        </div>
        {loadingAiJobs && aiJobs.length === 0 ? (
          <Form.Text className="text-muted">
            Loading AI image jobs...
          </Form.Text>
        ) : aiJobs.length === 0 ? (
          <Form.Text className="text-muted">
            No AI image jobs yet. Queue a batch and come back when the providers finish processing it.
          </Form.Text>
        ) : (
          <div className="d-flex flex-column gap-2">
            {aiJobs.map((job) => (
              <button
                key={job.id}
                type="button"
                className={`btn text-start border ${currentAiJob?.id === job.id ? 'border-primary' : 'border-secondary-subtle'}`}
                onClick={() => handleSelectAiJob(job.id)}
              >
                <div className="d-flex justify-content-between align-items-center">
                  <strong>{job.product_sku || 'Unassigned Product'} - {job.image_source}</strong>
                  <Badge bg={
                    job.status === 'completed'
                      ? 'success'
                      : job.status === 'cancelled'
                        ? 'dark'
                      : job.status === 'rejected'
                        ? 'dark'
                      : job.status === 'partial'
                        ? 'warning'
                        : job.status === 'failed'
                          ? 'danger'
                          : 'secondary'
                  }>
                    {job.status}
                  </Badge>
                </div>
                <small className="text-muted">
                  Scheduled: {new Date(job.scheduled_for).toLocaleString()}
                </small>
              </button>
            ))}
          </div>
        )}
      </div>

      {currentAiJob && (
        <div className="d-flex flex-column gap-3">
          {(canCancelAiJob(currentAiJob) || canDeleteAiJob(currentAiJob)) && (
            <div className="d-flex justify-content-end gap-2">
              {canDeleteAiJob(currentAiJob) && (
                <Button
                  type="button"
                  variant="outline-danger"
                  onClick={handleDeleteAiJob}
                  disabled={aiDeletingJobId === currentAiJob.id}
                >
                  {aiDeletingJobId === currentAiJob.id ? 'Deleting...' : 'Delete Job'}
                </Button>
              )}
              {canCancelAiJob(currentAiJob) && (
              <Button
                type="button"
                variant="outline-danger"
                onClick={handleCancelAiJob}
                disabled={aiCancellingJobId === currentAiJob.id}
              >
                {aiCancellingJobId === currentAiJob.id ? 'Cancelling...' : 'Cancel Job'}
              </Button>
              )}
            </div>
          )}
          {currentAiJob.prompts.map((promptItem) => (
            <div key={promptItem.id} className="border rounded p-3">
              <div className="d-flex justify-content-between align-items-center mb-3">
                <strong>{promptItem.prompt_text}</strong>
                <Badge bg={
                  promptItem.status === 'completed'
                    ? 'success'
                    : promptItem.status === 'cancelled'
                      ? 'dark'
                    : promptItem.status === 'rejected'
                      ? 'dark'
                    : promptItem.status === 'partial'
                      ? 'warning'
                      : promptItem.status === 'failed'
                        ? 'danger'
                        : 'secondary'
                }>
                  {promptItem.status}
                </Badge>
              </div>
              <Row className="g-3">
                {promptItem.results.filter((result) => result.status !== 'rejected').map((result) => {
                  const isAccepted = acceptedAiResult?.resultId === result.id
                  return (
                    <Col md={6} key={result.id}>
                      <div className={`border rounded p-3 h-100 ${isAccepted ? 'border-success' : ''}`}>
                        <div className="d-flex justify-content-between align-items-center mb-2">
                          <strong>{result.model_name}</strong>
                          {isAccepted && <Badge bg="success">Selected</Badge>}
                        </div>
                        {result.status === 'completed' && result.storage_url ? (
                          <>
                            <div style={{ position: 'relative', marginBottom: '0.75rem' }}>
                              <img
                                src={`${apiClient.baseUrl}/images/ai-jobs/results/${result.id}/preview?_cb=${apiClient.getCacheBuster()}`}
                                alt={`${result.model_name} generated result`}
                                className="img-fluid rounded"
                                onClick={() => setAiLightboxUrl(`${apiClient.baseUrl}/images/ai-jobs/results/${result.id}/preview?_cb=${apiClient.getCacheBuster()}`)}
                                style={{ width: '100%', maxHeight: '320px', objectFit: 'contain', background: 'rgba(255,255,255,0.04)', cursor: 'pointer' }}
                              />
                            </div>
                            <Button
                              type="button"
                              variant={isAccepted ? 'success' : 'outline-success'}
                              onClick={() => handleAcceptAiResult(result, promptItem.prompt_text)}
                            >
                              Use This Render
                            </Button>
                            <Button
                              type="button"
                              variant="outline-secondary"
                              className="ms-2"
                              onClick={() => handleDownloadAiImage(result.id, result.model_name)}
                            >
                              Download
                            </Button>
                            <Button
                              type="button"
                              variant="outline-danger"
                              className="ms-2"
                              onClick={() => handleRejectAiResult(result)}
                              disabled={aiRejectingResultId === result.id}
                            >
                              {aiRejectingResultId === result.id ? 'Rejecting...' : 'Reject'}
                            </Button>
                          </>
                        ) : result.status === 'failed' ? (
                          <Alert variant="danger" className="mb-0">
                            {result.error_message || 'Generation failed'}
                          </Alert>
                        ) : result.status === 'cancelled' ? (
                          <Alert variant="dark" className="mb-0">
                            {result.error_message || 'Generation cancelled'}
                          </Alert>
                        ) : (
                          <Alert variant="secondary" className="mb-0">
                            {result.status === 'pending'
                              ? 'Queued for batch processing'
                              : result.status === 'submitted'
                                ? 'Submitted to provider batch queue'
                                : 'Processing'}
                          </Alert>
                        )}
                      </div>
                    </Col>
                  )
                })}
                {promptItem.results.length > 0 && promptItem.results.every((result) => result.status === 'rejected') && (
                  <Col xs={12}>
                    <Alert variant="dark" className="mb-0">
                      All renders for this prompt were rejected.
                    </Alert>
                  </Col>
                )}
              </Row>
            </div>
          ))}
        </div>
      )}

      {acceptedAiResult && (
        <Alert variant="success" className="mt-3 mb-0">
          <strong>{acceptedAiResult.label}</strong> has been added to e-commerce images.
        </Alert>
      )}
    </>
  )

  return (
    <>
      <Modal show={show} onHide={handleHide} size="xl">
        <Modal.Header closeButton>
          <div className="flex-grow-1 me-2">
            <div className="d-flex flex-wrap align-items-center gap-2">
              <Modal.Title className="mb-0">{product ? 'Edit Product' : 'Add Product'}</Modal.Title>
              {product && (
                <Button
                  type="button"
                  variant="outline-primary"
                  size="sm"
                  disabled={loading || switchingLocale || pushingAllChannels || pushingChannelId != null}
                  onClick={handlePushProductToAllChannels}
                >
                  {pushingAllChannels ? (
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
              )}
              {product && languages.length > 0 && (
                <>
                  <span className="text-muted small">Language</span>
                  <ButtonGroup size="sm" aria-label="Product language">
                    {languages.map((lang) => {
                      const label = languageNames[lang] || lang.toUpperCase()
                      return (
                        <Button
                          key={lang}
                          type="button"
                          variant={editLocale === lang ? 'primary' : 'outline-secondary'}
                          disabled={loading || switchingLocale || pushingAllChannels}
                          onClick={() => switchEditLocale(lang)}
                          title={label}
                          aria-label={label}
                          className="px-2 py-1"
                          style={{ minWidth: '2.5rem', fontSize: '1.25rem', lineHeight: 1 }}
                        >
                          <span aria-hidden="true">{languageCodeToFlagEmoji(lang)}</span>
                        </Button>
                      )
                    })}
                  </ButtonGroup>
                  {switchingLocale && (
                    <span className="spinner-border spinner-border-sm text-secondary" role="status" />
                  )}
                </>
              )}
            </div>
            {product && languages.length > 0 && editLocale !== 'fr' &&
              !String(formData.desc_shopify || '').trim() &&
              !String(formData.desc_html || '').trim() && (
                <div className="mt-2">
                  <Button
                    type="button"
                    variant="outline-success"
                    size="sm"
                    disabled={loading || switchingLocale || pushingAllChannels}
                    onClick={handleTranslateFromFrenchAndPersist}
                  >
                    <i className="bi bi-translate me-1" aria-hidden="true" />
                    Translate from French and save
                  </Button>
                </div>
              )}
          </div>
          {product && productFamilyId && (
            <Button
              type="button"
              variant="primary"
              size="sm"
              className="fw-bold"
              onClick={() => onBackToFamily(productFamilyId)}
            >
              <i className="bi bi-arrow-left-circle me-1" aria-hidden="true" />
              Back to Family
            </Button>
          )}
        </Modal.Header>
        <Form onSubmit={handleSubmit}>
          <Modal.Body style={{ maxHeight: '70vh', overflowY: 'auto' }}>
            {pendingDraftRestore && (
              <Alert variant="warning" className="d-flex align-items-center justify-content-between mb-3">
                <span>
                  Unsaved local changes found ({Math.round((Date.now() - pendingDraftRestore._draftAt) / 60000)} min ago).
                </span>
                <div className="d-flex gap-2">
                  <Button type="button" size="sm" variant="warning" onClick={handleRestoreDraft}>Restore</Button>
                  <Button type="button" size="sm" variant="outline-secondary" onClick={handleDismissDraft}>Dismiss</Button>
                </div>
              </Alert>
            )}
            <div className="product-image-section mb-3">
              <div id="product-image-display" className="text-center">
                {ecommerceImages.length > 0 ? (
                  <>
                    <img src={apiClient.addCacheBuster(ecommerceImages[0].url)} alt={ecommerceImages[0].alt_text || "Product"} className="product-image-modal" style={{ maxWidth: '200px', maxHeight: '200px' }} />
                    <div className="d-flex justify-content-center align-items-center gap-2 mt-2">
                      <span className="text-muted small">{primaryImageFilename.fullName}</span>
                      <Button
                        type="button"
                        variant="outline-primary"
                        size="sm"
                        onClick={handleOpenImageNameModal}
                        title="Edit image name"
                      >
                        <i className="bi bi-pencil"></i>
                      </Button>
                    </div>
                  </>
                ) : acceptedAiResult ? (
                  <img src={apiClient.addCacheBuster(acceptedAiResult.url)} alt={`${acceptedAiResult.label} preview`} className="product-image-modal" style={{ maxWidth: '200px', maxHeight: '200px' }} />
                ) : (
                  <div className="product-image-placeholder">
                    <i className="bi bi-image"></i>
                  </div>
                )}
              </div>
            </div>

            {!product ? (
              <>
                <div className="modal-section-header">Product Information</div>
                <Form.Group className="mb-3">
                  <Form.Label>Barcode <span className="text-danger">*</span></Form.Label>
                  <Form.Control
                    type="text"
                    value={singleBarcode}
                    onChange={(e) => setSingleBarcode(e.target.value)}
                    placeholder="Enter product barcode"
                    required
                  />
                  <Form.Text className="text-muted">
                    Required. SKU will be auto-generated from this barcode.
                  </Form.Text>
                </Form.Group>

                <div className="modal-section-header">Dimensions</div>
                <Form.Text className="text-muted d-block mb-2">
                  Provide weight or measurement (at least one required).
                </Form.Text>
                <Row>
                  <Col md={6}>
                    <Form.Group className="mb-3">
                      <Form.Label>Weight (grams)</Form.Label>
                      <Form.Control
                        type="number"
                        name="weight"
                        value={formData.weight}
                        onChange={handleChange}
                        min="0"
                        step="0.01"
                      />
                    </Form.Group>
                  </Col>
                  <Col md={6}>
                    <Form.Group className="mb-3">
                      <Form.Label>Measurement</Form.Label>
                      <Form.Control
                        type="text"
                        name="measurement"
                        value={formData.measurement}
                        onChange={handleChange}
                      />
                    </Form.Group>
                  </Col>
                </Row>
                <Row>
                  <Col md={4}>
                    <Form.Group className="mb-3">
                      <Form.Label>Length</Form.Label>
                      <Form.Control
                        type="number"
                        name="length"
                        value={formData.length}
                        onChange={handleChange}
                        min="0"
                        step="0.01"
                      />
                    </Form.Group>
                  </Col>
                  <Col md={4}>
                    <Form.Group className="mb-3">
                      <Form.Label>Width</Form.Label>
                      <Form.Control
                        type="number"
                        name="width"
                        value={formData.width}
                        onChange={handleChange}
                        min="0"
                        step="0.01"
                      />
                    </Form.Group>
                  </Col>
                  <Col md={4}>
                    <Form.Group className="mb-3">
                      <Form.Label>Height</Form.Label>
                      <Form.Control
                        type="number"
                        name="height"
                        value={formData.height}
                        onChange={handleChange}
                        min="0"
                        step="0.01"
                      />
                    </Form.Group>
                  </Col>
                </Row>

                <div className="modal-section-header">Logistics Images</div>
                <ProductImageUpload
                  ecommerceImages={[]}
                  logisticsImageFiles={logisticsImageFiles}
                  logisticsImageUrls={logisticsImageUrls}
                  onLogisticsImagesChange={(files) => setLogisticsImageFiles(files)}
                  onLogisticsImageUrlsChange={(urls) => setLogisticsImageUrls(urls)}
                  onImageDelete={(url) => setImagesToDelete(prev => [...prev, url])}
                  onEcommerceImagesClick={() => {}}
                  isNewProduct={true}
                />

              </>
            ) : (
              <>
                <div className="modal-section-header">Basic Information</div>
                <Row>
                  <Col md={6}>
                    <Form.Group className="mb-3">
                      <Form.Label>SKU <span className="text-danger">*</span></Form.Label>
                      <Form.Control
                        type="text"
                        name="sku"
                        value={formData.sku}
                        onChange={handleChange}
                        required
                        disabled={true}
                      />
                    </Form.Group>
                    {hashedSkus.length > 0 && (
                      <Form.Group className="mb-3">
                        <Form.Label>Hashed SKUs <Badge bg="secondary" className="ms-1">Auto-generated</Badge></Form.Label>
                        <div className="d-flex gap-2 flex-wrap">
                          {hashedSkus.slice(0, 2).map((hash, index) => (
                            <Form.Control
                              key={index}
                              type="text"
                              value={hash}
                              readOnly
                              className="bg-light"
                              style={{ flex: '1 1 45%', minWidth: '150px' }}
                            />
                          ))}
                        </div>
                      </Form.Group>
                    )}
                    <Form.Group className="mb-3">
                      <Form.Label>Title</Form.Label>
                      <Form.Control
                        type="text"
                        name="title"
                        value={formData.title}
                        onChange={handleChange}
                      />
                    </Form.Group>
                    <Form.Group className="mb-3">
                      <Form.Label>Marketplace Title Variants <Badge bg="secondary" className="ms-1">{titleMktpVariants.length}/5</Badge></Form.Label>
                      <div className="title-mktp-variants-container">
                        {titleMktpVariants.map((variant, index) => (
                          <div key={index} className="d-flex gap-2 mb-2 align-items-center">
                            <Form.Control
                              type="text"
                              value={variant}
                              onChange={(e) => {
                                const newVariants = [...titleMktpVariants]
                                newVariants[index] = e.target.value
                                setTitleMktpVariants(newVariants)
                                markDirty()
                              }}
                              placeholder={`Variant ${index + 1}`}
                            />
                            <Button
                              type="button"
                              variant="outline-danger"
                              size="sm"
                              onClick={() => {
                                setTitleMktpVariants(titleMktpVariants.filter((_, i) => i !== index))
                                markDirty()
                              }}
                              title="Remove variant"
                            >
                              <i className="bi bi-trash"></i>
                            </Button>
                          </div>
                        ))}
                        {titleMktpVariants.length < 5 && (
                          <Button
                            type="button"
                            variant="outline-primary"
                            size="sm"
                            onClick={() => { setTitleMktpVariants([...titleMktpVariants, '']); markDirty() }}
                          >
                            <i className="bi bi-plus-lg"></i> Add Title Variant
                          </Button>
                        )}
                        {titleMktpVariants.length === 0 && (
                          <Form.Text className="text-muted">&nbsp;No marketplace title variants. Click to add one.</Form.Text>
                        )}
                      </div>
                    </Form.Group>
                    <Form.Group className="mb-3">
                      <Form.Label>Brand</Form.Label>
                      <div ref={brandDropdownRef} className="brand-autocomplete-wrapper" style={{ position: 'relative' }}>
                        <Form.Control
                          type="text"
                          name="brand"
                          value={formData.brand}
                          onChange={(e) => {
                            setBrandSearchTerm(e.target.value)
                            setFormData(prev => ({ ...prev, brand: e.target.value }))
                            setShowBrandDropdown(true)
                            markDirty()
                          }}
                          onFocus={() => setShowBrandDropdown(true)}
                          autoComplete="off"
                        />
                        {showBrandDropdown && filteredBrands.length > 0 && (
                          <div className="brand-dropdown-list border rounded" style={{
                            position: 'absolute',
                            top: '100%',
                            left: 0,
                            right: 0,
                            zIndex: 1000,
                            maxHeight: '200px',
                            overflowY: 'auto'
                          }}>
                            {filteredBrands.map(brand => (
                              <div
                                key={brand.id}
                                className="brand-dropdown-item p-2"
                                style={{ cursor: 'pointer' }}
                                onClick={() => {
                                  setFormData(prev => ({ ...prev, brand: brand.name }))
                                  setBrandSearchTerm('')
                                  setShowBrandDropdown(false)
                                  markDirty()
                                }}
                                onMouseEnter={(e) => e.target.classList.add('bg-secondary', 'bg-opacity-25')}
                                onMouseLeave={(e) => e.target.classList.remove('bg-secondary', 'bg-opacity-25')}
                              >
                                {brand.name}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    </Form.Group>
                    <Form.Group className="mb-3">
                      <Form.Label>Category</Form.Label>
                      <div className="input-group">
                        <Form.Control
                          type="text"
                          value={formData.categorie || ''}
                          placeholder="No category assigned"
                          readOnly
                        />
                        <Button
                          type="button"
                          variant="outline-primary"
                          onClick={() => setShowCategoryModal(true)}
                        >
                          <i className="bi bi-folder-plus"></i> Manage Category
                        </Button>
                      </div>
                    </Form.Group>
                  </Col>
                  <Col md={6}>
                    <Form.Group className="mb-3">
                      <Form.Label>Price</Form.Label>
                      <Form.Control
                        type="number"
                        step="0.01"
                        name="pa"
                        value={formData.pa}
                        onChange={handleChange}
                      />
                    </Form.Group>
                    <Form.Group className="mb-3">
                      <Form.Label>Stock Quantity</Form.Label>
                      <Form.Control
                        type="number"
                        name="stock"
                        value={formData.stock}
                        onChange={handleChange}
                        min="0"
                      />
                    </Form.Group>
                    <Form.Group className="mb-3">
                      <Form.Label>Weight (grams)</Form.Label>
                      <Form.Control
                        type="number"
                        name="weight"
                        value={formData.weight}
                        onChange={handleChange}
                        min="0"
                        step="0.01"
                      />
                    </Form.Group>
                  </Col>
                </Row>

                <div className="mb-3">
                  <Button
                    variant="outline-info"
                    onClick={() => setShowShopifyModal(true)}
                    className="w-100"
                  >
                    <i className="bi bi-shop me-2"></i>
                    Show Shopify ({languageNames[settings?.general?.language || preferences?.language || 'en'] || 'EN'})
                  </Button>
                </div>

                {!productFamilyId && (
                <ProductVariantsSection
                  ref={variantsSectionRef}
                  sku={formData.sku}
                  productTitle={formData.title}
                  hasVariants={hasVariants}
                  onHasVariantsChange={setHasVariants}
                  variants={productVariants}
                  onVariantsChange={setProductVariants}
                  onOpenProduct={handleOpenVariantProduct}
                  mergedIntoSku={mergedIntoSku}
                  mergedIntoTitle={mergedIntoTitle}
                  onMergedIntoChange={(newSku, newTitle) => {
                    setMergedIntoSku(newSku || '')
                    setMergedIntoTitle(newTitle || '')
                  }}
                  onPushAllChannels={handlePushFamilyToAllChannels}
                  pushingAllChannels={pushingAllChannels}
                  onPushProduct={handlePushVariantProduct}
                  pushingVariantSku={pushingVariantSku}
                  allChannels={allChannels}
                  markDirty={markDirty}
                  setAutoSaveStatus={setAutoSaveStatus}
                  clearDirty={() => {
                    isDirtyRef.current = false
                    const sku = (formData.sku || product?.sku || '').trim()
                    if (sku) {
                      try { localStorage.removeItem(`product_draft_${sku}`) } catch (e) {}
                    }
                  }}
                />
                )}

                {productFamilyId && (
                  <div className="mb-3">
                    <div className="modal-section-header">Variants ({familyMembers.length})</div>
                    {loadingFamilyMembers && (
                      <div className="text-muted small">Loading variants…</div>
                    )}
                    {!loadingFamilyMembers && familyMembers.length === 0 && (
                      <div className="text-muted small">No other variants in this family.</div>
                    )}
                    <div className="d-flex flex-column gap-2">
                      {familyMembers.map((m) => {
                        const img = (m.ecommerce_images || [])[0]
                        const imgUrl = typeof img === 'string' ? img : img?.url
                        return (
                          <div key={m.sku} className="d-flex align-items-center gap-2 p-2 border rounded">
                            {imgUrl ? (
                              <img
                                src={imgUrl}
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
                              className="text-primary text-truncate"
                              style={{ cursor: 'pointer', flex: '0 1 auto', minWidth: 0 }}
                              role="button"
                              title={`Open ${m.title || m.sku}`}
                              onClick={() => handleOpenVariantProduct(m.sku)}
                            >
                              {m.title || m.sku}
                            </span>
                            <div className="flex-grow-1" style={{ minWidth: 0 }} />
                            {m.measurement && (
                              <Badge bg="primary" className="flex-shrink-0">{m.measurement}</Badge>
                            )}
                            <Badge bg="secondary" className="flex-shrink-0">{m.sku}</Badge>
                            <Badge bg={m.stock > 0 ? 'success' : 'danger'} className="flex-shrink-0">
                              Stock: {m.stock ?? 0}
                            </Badge>
                          </div>
                        )
                      })}
                    </div>
                  </div>
                )}

                {!productFamilyId && (
                  <div className="mb-3" style={{ position: 'relative', maxWidth: '420px' }}>
                    {!showCombinePicker ? (
                      <Button
                        type="button"
                        variant="outline-primary"
                        size="sm"
                        onClick={() => setShowCombinePicker(true)}
                      >
                        <i className="bi bi-boxes me-1"></i>
                        Combine into one product
                      </Button>
                    ) : (
                      <>
                        <Form.Control
                          type="text"
                          size="sm"
                          autoFocus
                          placeholder="Search by SKU, title, or barcode to combine..."
                          value={combineSearchQuery}
                          disabled={combiningProduct}
                          onChange={(e) => setCombineSearchQuery(e.target.value)}
                          onBlur={() => setTimeout(() => setShowCombinePicker(false), 150)}
                        />
                        {combineSearchQuery.trim() && (
                          <div
                            className="border rounded shadow-sm bg-body"
                            style={{ position: 'absolute', top: '100%', left: 0, right: 0, zIndex: 20, maxHeight: '280px', overflowY: 'auto' }}
                          >
                            {combineSearching && <div className="p-2 text-muted small">Searching...</div>}
                            {!combineSearching && combineSearchResults.length === 0 && (
                              <div className="p-2 text-muted small">No matching products found</div>
                            )}
                            {!combineSearching && combineSearchResults.map((candidate) => (
                              <div
                                key={candidate.sku}
                                className="d-flex align-items-center gap-2 p-2 border-bottom"
                                style={{ cursor: 'pointer' }}
                                onMouseDown={(e) => {
                                  e.preventDefault()
                                  handleCombineSelect(candidate)
                                }}
                              >
                                <div className="flex-grow-1 text-truncate">
                                  <div className="text-truncate">{candidate.title || <span className="text-muted">Untitled</span>}</div>
                                  <div className="small text-muted text-truncate">{candidate.sku}</div>
                                </div>
                              </div>
                            ))}
                          </div>
                        )}
                      </>
                    )}
                  </div>
                )}

                <div className="modal-section-header">Dimensions</div>
                <Row>
                  <Col md={3}>
                    <Form.Group className="mb-3">
                      <Form.Label>Length</Form.Label>
                      <Form.Control
                        type="number"
                        name="length"
                        value={formData.length}
                        onChange={handleChange}
                        min="0"
                      />
                    </Form.Group>
                  </Col>
                  <Col md={3}>
                    <Form.Group className="mb-3">
                      <Form.Label>Width</Form.Label>
                      <Form.Control
                        type="number"
                        name="width"
                        value={formData.width}
                        onChange={handleChange}
                        min="0"
                      />
                    </Form.Group>
                  </Col>
                  <Col md={3}>
                    <Form.Group className="mb-3">
                      <Form.Label>Height</Form.Label>
                      <Form.Control
                        type="number"
                        name="height"
                        value={formData.height}
                        onChange={handleChange}
                        min="0"
                      />
                    </Form.Group>
                  </Col>
                  <Col md={3}>
                    <Form.Group className="mb-3">
                      <Form.Label>Measurement</Form.Label>
                      <Form.Control
                        type="text"
                        name="measurement"
                        value={formData.measurement}
                        onChange={handleChange}
                      />
                    </Form.Group>
                  </Col>
                </Row>

                <div
                  className="modal-section-header d-flex align-items-center justify-content-between"
                  style={{ cursor: 'pointer' }}
                  onClick={() => setShowSalesChannels(!showSalesChannels)}
                >
                  <span>Sales Channels</span>
                  <i className={`bi bi-chevron-${showSalesChannels ? 'up' : 'down'}`}></i>
                </div>
                {showSalesChannels && (
                  <ProductChannelsSelector
                    allChannels={allChannels}
                    selectedChannels={channels}
                    onChange={(v) => { setChannels(v); markDirty() }}
                    productSku={(formData.sku || '').trim()}
                    onPushProduct={handleRequestPushProduct}
                    pushingChannelId={pushingChannelId}
                    pushingAllChannels={pushingAllChannels}
                    ecommerceImages={ecommerceImages}
                    channelImages={channelImages}
                    onChannelImagesChange={(v) => { setChannelImages(v); markDirty() }}
                    canEditPrices={hasPermission('super_admin')}
                    familyVariants={productVariants}
                    variantOwnImages={variantOwnImages}
                    variantSelectedImages={variantSelectedImages}
                    onVariantImageToggle={handleVariantImageToggle}
                    variantOwnChannels={variantOwnChannels}
                    onVariantChannelPriceChange={handleVariantChannelPriceChange}
                    onPushProductWithVariants={handlePushProductWithVariants}
                    pushingVariantsChannelId={pushingVariantsChannelId}
                  />
                )}

                <div className="modal-section-header">Product Flags &amp; Safety</div>
                <Form.Check
                  type="checkbox"
                  id="is_dangerous"
                  label="Dangerous Product"
                  name="is_dangerous"
                  checked={formData.is_dangerous}
                  onChange={handleChange}
                />
                <Form.Check
                  type="checkbox"
                  id="is_dropshipping"
                  label="Dropshipping Product"
                  name="is_dropshipping"
                  checked={formData.is_dropshipping}
                  onChange={handleChange}
                />
                <Form.Check
                  type="checkbox"
                  id="is_clearance"
                  label="Clearance Product"
                  name="is_clearance"
                  checked={formData.is_clearance}
                  onChange={handleChange}
                />

                <div className="modal-section-header">Images</div>
                <ProductImageUpload
                  ecommerceImages={ecommerceImages}
                  logisticsImageFiles={logisticsImageFiles}
                  logisticsImageUrls={logisticsImageUrls}
                  onLogisticsImagesChange={(files) => { setLogisticsImageFiles(files); markDirty() }}
                  onLogisticsImageUrlsChange={(urls) => { setLogisticsImageUrls(urls); markDirty() }}
                  onImageDelete={(url) => setImagesToDelete(prev => [...prev, url])}
                  onEcommerceImagesClick={() => setShowEcommerceImagesModal(true)}
                />

                <div className="mb-3">
                  <div className="d-flex align-items-center gap-2 mb-2">
                    <Button
                      variant="outline-secondary"
                      size="sm"
                      onClick={handleAnalyzeLogisticsImages}
                      disabled={!logisticsImageUrls.length || logisticsAnalysisLoading}
                    >
                      {logisticsAnalysisLoading ? (
                        <><Spinner animation="border" size="sm" className="me-1" />Analyzing…</>
                      ) : (
                        'Analyze Logistics Images'
                      )}
                    </Button>
                    {logisticsAnalysisText && (
                      <Button
                        variant="outline-secondary"
                        size="sm"
                        onClick={() => {
                          navigator.clipboard.writeText(logisticsAnalysisText)
                          showToast('Copied to clipboard', 'success')
                        }}
                      >
                        Copy
                      </Button>
                    )}
                  </div>
                  {logisticsAnalysisText && (
                    <Form.Control
                      as="textarea"
                      rows={8}
                      readOnly
                      value={logisticsAnalysisText}
                      style={{ fontFamily: 'monospace', fontSize: '0.85rem' }}
                    />
                  )}
                </div>

                {renderAiImageSection()}

                <div className="modal-section-header">Additional Information</div>
                <Row>
                  <Col md={6}>
                    <Form.Group className="mb-3">
                      <Form.Label>Barcodes</Form.Label>
                      <div className="input-group">
                        <Form.Control
                          type="text"
                          value={barcodes.length > 0 ? `${barcodes.length} barcode(s)` : ''}
                          placeholder="No barcodes configured"
                          readOnly
                        />
                        <Button
                          type="button"
                          variant="outline-primary"
                          onClick={() => setShowBarcodeModal(true)}
                        >
                          <i className="bi bi-upc-scan"></i> Manage Barcodes
                        </Button>
                      </div>
                    </Form.Group>
                  </Col>
                  <Col md={6}>
                    <Form.Group className="mb-3">
                      <Form.Label>Batch Code</Form.Label>
                      <Form.Control
                        type="text"
                        name="batchcode"
                        value={formData.batchcode}
                        onChange={handleChange}
                      />
                    </Form.Group>
                  </Col>
                </Row>
                <Row>
                  <Col md={6}>
                    <Form.Group className="mb-3">
                      <Form.Label>Category Metafields</Form.Label>
                      <div className="input-group">
                        <Form.Control
                          type="text"
                          value={Object.keys(metafields).length > 0 ? `Manage category metafield(s)` : ''}
                          placeholder="No category metafields configured"
                          readOnly
                        />
                        <Button
                          type="button"
                          variant="outline-primary"
                          onClick={() => setShowMetafieldsModal(true)}
                        >
                          <i className="bi bi-tags"></i> Manage Metafields
                        </Button>
                      </div>
                    </Form.Group>
                  </Col>
                </Row>
                <Row>
                  <Col md={12}>
                    <Form.Group className="mb-3">
                      <Form.Label>Certificates</Form.Label>
                      <div className="border rounded p-3">
                        <div className="d-flex flex-wrap gap-2 mb-3">
                          <Button
                            type="button"
                            variant="outline-primary"
                            onClick={() => certificateFileInputRef.current?.click()}
                          >
                            <i className="bi bi-paperclip"></i> Add Certificates
                          </Button>
                          <Form.Text className="text-muted align-self-center">
                            Upload PDF or image files
                          </Form.Text>
                        </div>
                        <Form.Control
                          ref={certificateFileInputRef}
                          type="file"
                          accept="application/pdf,image/*"
                          multiple
                          className="d-none"
                          onChange={handleCertificatesSelected}
                        />

                        {certificates.length === 0 && certificateFiles.length === 0 ? (
                          <div className="text-muted">No certificates added</div>
                        ) : (
                          <div className="d-flex flex-column gap-2">
                            {certificates.map((certificate) => (
                              <div
                                key={certificate.url}
                                className="d-flex align-items-center justify-content-between border rounded px-3 py-2"
                              >
                                <div className="d-flex align-items-center gap-2">
                                  <i
                                    className={`bi ${
                                      isCertificatePdf(certificate)
                                        ? 'bi-file-earmark-pdf'
                                        : 'bi-file-earmark-image'
                                    }`}
                                  ></i>
                                  <span>{certificate.name}</span>
                                </div>
                                <div className="d-flex gap-2">
                                  <Button
                                    type="button"
                                    variant="outline-primary"
                                    size="sm"
                                    onClick={() => handleOpenCertificate(certificate)}
                                  >
                                    {isCertificatePdf(certificate) ? 'Open PDF' : 'Preview'}
                                  </Button>
                                  <Button
                                    type="button"
                                    variant="outline-danger"
                                    size="sm"
                                    onClick={() => handleRemoveCertificate(certificate.url)}
                                  >
                                    Remove
                                  </Button>
                                </div>
                              </div>
                            ))}
                            {certificateFiles.map((pendingCertificate, index) => {
                              const file = pendingCertificate.file
                              return (
                              <div
                                key={`${file.name}-${index}`}
                                className="d-flex flex-wrap align-items-center justify-content-between border rounded px-3 py-2 gap-2"
                              >
                                <div className="d-flex align-items-center gap-2 flex-grow-1">
                                  <i
                                    className={`bi ${
                                      file.type === 'application/pdf'
                                        ? 'bi-file-earmark-pdf'
                                        : 'bi-file-earmark-image'
                                    }`}
                                  ></i>
                                  <div className="d-flex flex-column flex-grow-1 gap-1">
                                    <Form.Control
                                      type="text"
                                      size="sm"
                                      value={pendingCertificate.displayName}
                                      placeholder=""
                                      onChange={(event) => handlePendingCertificateNameChange(index, event.target.value)}
                                    />
                                    <span className="small text-muted">{file.name}</span>
                                  </div>
                                  <Badge bg="secondary">Pending</Badge>
                                </div>
                                <Button
                                  type="button"
                                  variant="outline-danger"
                                  size="sm"
                                  onClick={() => handleRemovePendingCertificate(index)}
                                >
                                  Remove
                                </Button>
                              </div>
                              )
                            })}
                          </div>
                        )}
                      </div>
                    </Form.Group>
                  </Col>
                </Row>

                <div className="modal-section-header">Descriptions</div>
                <Row>
                  <Col md={6}>
                    <Form.Group className="mb-3">
                      <Form.Label>Plain Text Description</Form.Label>
                      <div className="input-group">
                        <Form.Control
                          as="textarea"
                          rows={3}
                          name="desc_shopify"
                          value={formData.desc_shopify}
                          onChange={handleChange}
                          placeholder="Plain text description for Shopify"
                          disabled={enhancingPlainText}
                        />
                        <Button
                          type="button"
                          variant="outline-primary"
                          onClick={() => handleEnhanceDescription('plain_text')}
                          disabled={enhancingPlainText}
                          title="Enhance plain text description using AI"
                        >
                          {enhancingPlainText ? (
                            <>
                              <span className="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>
                              Enhancing...
                            </>
                          ) : (
                            <>
                              <i className="bi bi-magic"></i> Enhance
                            </>
                          )}
                        </Button>
                      </div>
                    </Form.Group>
                  </Col>
                  <Col md={6}>
                    <Form.Group className="mb-3">
                      <Form.Label>HTML Description</Form.Label>
                      <div className="input-group">
                        <Form.Control
                          as="textarea"
                          rows={3}
                          name="desc_html"
                          value={formData.desc_html}
                          onChange={handleChange}
                          placeholder="HTML formatted description"
                          disabled={enhancingHtml}
                        />
                        <Button
                          type="button"
                          variant="outline-primary"
                          onClick={() => handleEnhanceDescription('html')}
                          disabled={enhancingHtml}
                          title="Enhance HTML description using AI"
                        >
                          {enhancingHtml ? (
                            <>
                              <span className="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>
                              Enhancing...
                            </>
                          ) : (
                            <>
                              <i className="bi bi-magic"></i> Enhance
                            </>
                          )}
                        </Button>
                      </div>
                    </Form.Group>
                  </Col>
                </Row>

                <div className="modal-section-header">Translation</div>
                <Row>
                  <Col md={3}>
                    <Form.Group className="mb-3">
                      <Form.Label>Source Language</Form.Label>
                      <Form.Select
                        value={sourceLanguage}
                        onChange={(e) => setSourceLanguage(e.target.value)}
                      >
                        {languages.map(lang => (
                          <option key={lang} value={lang}>
                            {languageNames[lang] || lang}
                          </option>
                        ))}
                      </Form.Select>
                      <Form.Text className="text-muted">Language to translate from</Form.Text>
                    </Form.Group>
                  </Col>
                  <Col md={3}>
                    <Form.Group className="mb-3">
                      <Form.Label>Target Language</Form.Label>
                      <Form.Select
                        value={targetLanguage}
                        onChange={(e) => setTargetLanguage(e.target.value)}
                      >
                        <option value="">Select language...</option>
                        {languages.map(lang => (
                          <option key={lang} value={lang}>
                            {languageNames[lang] || lang}
                          </option>
                        ))}
                      </Form.Select>
                      <Form.Text className="text-muted">Language to translate to</Form.Text>
                    </Form.Group>
                  </Col>
                  <Col md={6}>
                    <Form.Group className="mb-3">
                      <Form.Label>&nbsp;</Form.Label>
                      <div className="d-grid gap-2">
                        <Button
                          type="button"
                          variant="outline-primary"
                          onClick={handleGetCurrentTranslation}
                          disabled={!targetLanguage}
                        >
                          <i className="bi bi-translate"></i> Get Current Translation
                        </Button>
                        <Button
                          type="button"
                          variant="outline-primary"
                          onClick={handleTranslateWithAI}
                          disabled={!sourceLanguage || !targetLanguage}
                        >
                          <i className="bi bi-robot"></i> Translate with AI
                        </Button>
                      </div>
                    </Form.Group>
                  </Col>
                </Row>

                {/* Checklist - Organized into 3 sections */}
                <div className="modal-section-header">Checklist</div>
                <div className="seo-checklist" id="seo-summary">
                  {Object.keys(checklist).length === 0 ? (
                    <div className="text-muted text-center py-3">
                      <i className="bi bi-clipboard-check me-2"></i>
                      Save the product to see checklist
                    </div>
                  ) : (
                    <>
                      {(() => {
                        const autoCalculatedFields = [
                          'images_count', 'metafields_count', 'images_webp', 'alt_text',
                          'batchcode', 'logistics_image', 'image_dimensions_1200x1200'
                        ]
                        
                        const formatLabel = (str) => {
                          const labelMap = {
                            'images_count': '7 Images',
                            'metafields_count': '3 Metafields',
                            'image_dimensions_1200x1200': 'Images 1200×1200',
                            'images_webp': 'Images Webp',
                            'image_quality': 'Image Quality',
                            'alt_text': 'Alt Text',
                            'image_name': 'Image Name',
                            'description': 'Description',
                            'batchcode': 'Batchcode',
                            'logistics_image': 'Logistics Image',
                            'category_bind': 'Category Bind',
                            'is_dangerous': 'Is Dangerous',
                            'is_dropshipping': 'Is Dropshipping',
                            'is_clearance': 'Is Clearance',
                            'dimensions': 'Dimensions',
                            'sales_channels_management': 'Sales Channel',
                            'price_per_channel': 'Price Per Channel',
                            'logistics_image_ecommerce_image': 'Logistics Image = Ecommerce Image'
                          }
                          
                          if (labelMap[str]) {
                            return labelMap[str]
                          }

                          return str
                            .split('_')
                            .map(word => word.charAt(0).toUpperCase() + word.slice(1))
                            .join(' ')
                        }
                        
                        const renderChecklistItem = (key, value) => {
                          const isReadOnly = autoCalculatedFields.includes(key)
                          
                          return (
                            <div 
                              key={key} 
                              className="d-flex align-items-center justify-content-between py-2 border-bottom"
                            >
                              <div className="d-flex align-items-center">
                                <Form.Check
                                  type="checkbox"
                                  id={`checklist-${key}`}
                                  checked={!!value}
                                  disabled={isReadOnly}
                                  onChange={(e) => {
                                    if (!isReadOnly) {
                                      setChecklist(prev => ({
                                        ...prev,
                                        [key]: e.target.checked
                                      }))
                                      markDirty()
                                    }
                                  }}
                                  className="me-2"
                                />
                                <label 
                                  htmlFor={`checklist-${key}`}
                                  className={isReadOnly ? 'text-muted mb-0' : 'mb-0'}
                                  style={{ cursor: isReadOnly ? 'default' : 'pointer' }}
                                >
                                  {formatLabel(key)}
                                </label>
                              </div>
                              <div className="d-flex align-items-center">
                                {isReadOnly && (
                                  <Badge bg="secondary" className="ms-1" title="Auto-calculated based on product data">
                                    <i className="bi bi-lock-fill"></i>
                                  </Badge>
                                )}
                                {key === 'image_dimensions_1200x1200' && validatingImageDimensions ? (
                                  <Badge bg="info" className="ms-2">
                                    <span className="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>
                                    Validating...
                                  </Badge>
                                ) : value ? (
                                  <Badge bg="success" className="ms-2">
                                    <i className="bi bi-check-lg me-1"></i>Pass
                                  </Badge>
                                ) : (
                                  <Badge bg="warning" text="dark" className="ms-2">
                                    <i className="bi bi-x-lg me-1"></i>Fail
                                  </Badge>
                                )}
                              </div>
                            </div>
                          )
                        }
                        
                        // Categorize checklist items based on ProductChecklist model
                        const seoItems = [
                          'images_count', 
                          'images_webp', 
                          'image_quality', 
                          'metafields_count', 
                          'alt_text', 
                          'image_name', 
                          'image_dimensions_1200x1200',
                          'description'
                        ]
                        const logisticsItems = [
                          'batchcode', 
                          'logistics_image', 
                          'category_bind', 
                          'is_dangerous', 
                          'dimensions'
                        ]
                        const othersItems = [
                          'sales_channels_management', 
                          'price_per_channel',
                          'logistics_image_ecommerce_image'
                        ]

                        const allChecklistKeys = Object.keys(checklist)

                        const seoFiltered = seoItems.filter(key => allChecklistKeys.includes(key))
                        const logisticsFiltered = logisticsItems.filter(key => allChecklistKeys.includes(key))
                        const othersFiltered = othersItems.filter(key => allChecklistKeys.includes(key))
                        
                        // Catch-all for any fields not in the defined categories
                        const allDefinedItems = [...seoItems, ...logisticsItems, ...othersItems]
                        const uncategorizedItems = allChecklistKeys.filter(key => !allDefinedItems.includes(key))
                        
                        return (
                          <>
                            {seoFiltered.length > 0 && (
                              <div className="border rounded p-3 mb-3">
                                <h6 className="mb-3 text-primary">
                                  <i className="bi bi-search me-2"></i>SEO
                                </h6>
                                {seoFiltered.map(key => renderChecklistItem(key, checklist[key]))}
                              </div>
                            )}

                            {logisticsFiltered.length > 0 && (
                              <div className="border rounded p-3 mb-3">
                                <h6 className="mb-3 text-info">
                                  <i className="bi bi-box-seam me-2"></i>Logistics
                                </h6>
                                {logisticsFiltered.map(key => renderChecklistItem(key, checklist[key]))}
                              </div>
                            )}

                            {(othersFiltered.length > 0 || uncategorizedItems.length > 0) && (
                              <div className="border rounded p-3 mb-3">
                                <h6 className="mb-3 text-secondary">
                                  <i className="bi bi-three-dots me-2"></i>Others
                                </h6>
                                {othersFiltered.map(key => renderChecklistItem(key, checklist[key]))}
                                {uncategorizedItems.map(key => renderChecklistItem(key, checklist[key]))}
                              </div>
                            )}
                          </>
                        )
                      })()}
                      <p className="text-muted small mt-2 mb-0">
                        <i className="bi bi-info-circle me-1"></i>
                        Locked items are auto-calculated. Other items can be toggled manually.
                      </p>
                    </>
                  )}
                </div>
              </>
            )}
          </Modal.Body>
          <Modal.Footer>
            <div className="me-auto">
              {product && autoSaveStatus === 'pending' && (
                <span className="text-muted small">Unsaved changes…</span>
              )}
              {product && autoSaveStatus === 'saving' && (
                <span className="text-muted small">
                  <span className="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true" />
                  Saving…
                </span>
              )}
              {product && autoSaveStatus === 'saved' && (
                <span className="text-success small">
                  <i className="bi bi-check-circle me-1" />
                  Saved
                </span>
              )}
            </div>
            {product ? (
              <Button
                type="button"
                variant="secondary"
                onClick={handleHide}
                disabled={autoSaveStatus === 'saving'}
              >
                {autoSaveStatus === 'saving' ? 'Saving…' : 'Close'}
              </Button>
            ) : (
              <>
                <Button variant="secondary" onClick={onHide} disabled={loading}>
                  Cancel
                </Button>
                <Button variant="primary" type="submit" disabled={loading}>
                  {loading ? 'Adding...' : 'Add Product'}
                </Button>
              </>
            )}
          </Modal.Footer>
        </Form>
      </Modal>

      <BarcodeManagementModal
        show={showBarcodeModal}
        onHide={() => setShowBarcodeModal(false)}
        productSku={product?.sku || product?.id}
        barcodes={barcodes}
        onBarcodesChange={setBarcodes}
      />

      <MetafieldsManagementModal
        show={showMetafieldsModal}
        onHide={() => {
          setShowMetafieldsModal(false)
          setLoading(false)
        }}
        productSku={product?.sku || product?.id}
        metafields={metafields}
        onMetafieldsChange={setMetafields}
      />

      <CategoryManagementModal
        show={showCategoryModal}
        onHide={() => setShowCategoryModal(false)}
        productSku={product?.sku || product?.id}
        currentCategory={formData.categorie}
        currentCategoryId={productCategoryId}
        onCategoryChange={(categoryResponse) =>
          applyCategoryMetafieldSchema(
            categoryResponse?.category_id,
            categoryResponse?.category_path
          )
        }
      />

      <EcommerceImagesModal
        show={showEcommerceImagesModal}
        onHide={() => setShowEcommerceImagesModal(false)}
        productSku={product?.sku || product?.id || formData.sku}
        ecommerceImages={ecommerceImages}
        onImagesChange={(images) => {
          setEcommerceImages(images)
          const validUrls = new Set(images.map((img) => img.url))
          setChannelImages((prev) => {
            const cleaned = {}
            for (const [channelName, urls] of Object.entries(prev)) {
              if (urls == null) { cleaned[channelName] = null; continue }
              const filtered = urls.filter((u) => validUrls.has(u))
              cleaned[channelName] = filtered.length > 0 ? filtered : null
            }
            return cleaned
          })
          markDirty()
        }}
        onImageDelete={(url) => setImagesToDelete(prev => [...prev, url])}
      />

      <ShopifyInfoModal
        show={showShopifyModal}
        onHide={() => setShowShopifyModal(false)}
        productSku={product?.sku || product?.id}
        language={settings?.general?.language || preferences?.language || 'en'}
        languageName={languageNames[settings?.general?.language || preferences?.language || 'en'] || 'EN'}
      />

      <Modal
        show={!!previewCertificate}
        onHide={() => setPreviewCertificate(null)}
        centered
        size="lg"
      >
        <Modal.Header closeButton>
          <Modal.Title>{previewCertificate?.name || 'Certificate Preview'}</Modal.Title>
        </Modal.Header>
        <Modal.Body className="text-center">
          {previewCertificate && isCertificateImage(previewCertificate) && (
            <img
              src={previewCertificate.url}
              alt={previewCertificate.name}
              className="img-fluid rounded"
              style={{ maxHeight: '70vh' }}
            />
          )}
        </Modal.Body>
      </Modal>

      <Modal show={showImageNameModal} onHide={() => setShowImageNameModal(false)} centered>
        <Modal.Header closeButton>
          <Modal.Title>Edit Image Name</Modal.Title>
        </Modal.Header>
        <Modal.Body>
          <Form.Group className="mb-0">
            <Form.Label>Image Name</Form.Label>
            <div className="input-group">
              <Form.Control
                type="text"
                value={imageNameInput}
                onChange={(e) => setImageNameInput(e.target.value)}
                placeholder="Enter image name"
              />
              {imageNameExtension && (
                <span className="input-group-text">{imageNameExtension}</span>
              )}
            </div>
          </Form.Group>
        </Modal.Body>
        <Modal.Footer>
          <Button
            variant="secondary"
            onClick={() => setShowImageNameModal(false)}
          >
            Cancel
          </Button>
          <Button variant="primary" onClick={handleRenameImage}>
            Save
          </Button>
        </Modal.Footer>
      </Modal>
    </>
  )
}

export default ProductModal
