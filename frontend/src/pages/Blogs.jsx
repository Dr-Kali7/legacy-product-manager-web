import React, { useEffect, useMemo, useRef, useState } from 'react'
import {
  Badge,
  Button,
  Card,
  Col,
  Container,
  Form,
  Row,
  Table,
} from 'react-bootstrap'
import { useAuth } from '../contexts/AuthContext'
import useBlogs from '../hooks/useBlogs'
import apiClient from '../services/api'

const STORE_OPTIONS = ['FR', 'DE', 'ES', 'IT', 'UK']
const SYNC_STATUS_VARIANTS = {
  done: 'success',
  synced: 'success',
  disabled: 'secondary',
  failed: 'danger',
  pending: 'warning',
}

const emptyForm = {
  title: '',
  excerpt: '',
  content: '',
  image_url: '',
  image_alt_text: '',
  author: '',
  tags: '',
  source_language: 'en',
  source_store: 'FR',
  target_stores: ['DE', 'ES', 'IT', 'UK'],
  shopify_blog_title: 'Blog',
  shopify_blog_handle: '',
  is_published: false,
}

const fileToDataUrl = (file) => new Promise((resolve, reject) => {
  const reader = new FileReader()
  reader.onload = () => resolve(reader.result)
  reader.onerror = () => reject(new Error('Failed to read image file'))
  reader.readAsDataURL(file)
})

const buildHandlePreview = (title, customHandle) => {
  const source = (customHandle || title || '').toLowerCase().trim()
  const limitedByWords = source
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 8)
    .join(' ')
  const normalized = source.replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '')
  const normalizedLimited = limitedByWords
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
  return normalizedLimited || normalized || 'blog-post'
}

const TEXT_TOOLBAR_ITEMS = [
  { key: 'paragraph', label: 'Paragraph', type: 'block', block: 'paragraph' },
  { key: 'h2', label: 'Heading', type: 'block', block: 'heading' },
  { key: 'bold', label: 'B', type: 'wrap', before: '<strong>', after: '</strong>' },
  { key: 'italic', label: 'I', type: 'wrap', before: '<em>', after: '</em>', className: 'fst-italic' },
  { key: 'underline', label: 'U', type: 'wrap', before: '<u>', after: '</u>', className: 'text-decoration-underline' },
  { key: 'bullet', icon: 'bi-list-ul', type: 'block', block: 'list' },
  { key: 'link', icon: 'bi-link-45deg', type: 'insert', insert: 'link' },
  { key: 'image', icon: 'bi-image', type: 'insert', insert: 'image' },
]

function Blogs() {
  const { blogs, loading, createBlog, updateBlog, deleteBlog, syncBlog, translateBlog } = useBlogs()
  const { hasPermission } = useAuth()

  const canEdit = hasPermission('super_admin') || hasPermission('editor')

  const [showModal, setShowModal] = useState(false)
  const [editingBlog, setEditingBlog] = useState(null)
  const [formData, setFormData] = useState(emptyForm)
  const [supportedLanguages, setSupportedLanguages] = useState([])
  const [languageNames, setLanguageNames] = useState({})
  const [translateLanguages, setTranslateLanguages] = useState([])
  const [selectedImageFile, setSelectedImageFile] = useState(null)
  const [imagePreview, setImagePreview] = useState('')
  const [isSaving, setIsSaving] = useState(false)
  const contentEditorRef = useRef(null)
  const excerptEditorRef = useRef(null)

  useEffect(() => {
    const loadLanguages = async () => {
      try {
        const response = await apiClient.getSupportedLanguages()
        if (response?.languages) {
          setSupportedLanguages(response.languages)
          setLanguageNames(response.language_names || {})
        }
      } catch (error) {
        console.error('Failed to load supported languages:', error)
      }
    }

    loadLanguages()
  }, [])

  const sortedBlogs = useMemo(() => {
    return [...blogs].sort((a, b) => {
      const aDate = new Date(a.updated_at || a.created_at || 0).getTime()
      const bDate = new Date(b.updated_at || b.created_at || 0).getTime()
      return bDate - aDate
    })
  }, [blogs])

  const openCreateModal = () => {
    setEditingBlog(null)
    setTranslateLanguages([])
    setSelectedImageFile(null)
    setImagePreview('')
    setFormData(emptyForm)
    setShowModal(true)
  }

  const openEditModal = (blog) => {
    setEditingBlog(blog)
    setTranslateLanguages([])
    setFormData({
      title: blog.title || '',
      excerpt: blog.excerpt || '',
      content: blog.content || '',
      image_url: blog.image_url || '',
      image_alt_text: blog.image_alt_text || '',
      author: blog.author || '',
      tags: (blog.tags || []).join(', '),
      source_language: blog.source_language || 'en',
      source_store: blog.source_store || 'FR',
      target_stores: blog.target_stores || [],
      shopify_blog_title: blog.shopify_blog_title || 'Blog',
      shopify_blog_handle: blog.shopify_blog_handle || '',
      is_published: blog.is_published || false,
    })
    setSelectedImageFile(null)
    setImagePreview(blog.image_url || '')
    setShowModal(true)
  }

  const closeModal = () => {
    setShowModal(false)
    setEditingBlog(null)
    setTranslateLanguages([])
    setSelectedImageFile(null)
    setImagePreview('')
    setIsSaving(false)
    setFormData(emptyForm)
  }

  const handleChange = (event) => {
    const { name, value, type, checked } = event.target
    setFormData((prev) => {
      const nextValue = type === 'checkbox' ? checked : value
      const nextForm = {
        ...prev,
        [name]: nextValue,
      }

      if (name === 'title') {
        const currentAutoHandle = buildHandlePreview(prev.title, '')
        const hasCustomHandle = prev.shopify_blog_handle && prev.shopify_blog_handle !== currentAutoHandle

        if (!hasCustomHandle) {
          nextForm.shopify_blog_handle = buildHandlePreview(value, '')
        }
      }

      return nextForm
    })
  }

  const toggleStore = (storeCode) => {
    setFormData((prev) => {
      const exists = prev.target_stores.includes(storeCode)
      return {
        ...prev,
        target_stores: exists
          ? prev.target_stores.filter((store) => store !== storeCode)
          : [...prev.target_stores, storeCode],
      }
    })
  }

  const toggleTranslateLanguage = (language) => {
    setTranslateLanguages((prev) => (
      prev.includes(language)
        ? prev.filter((lang) => lang !== language)
        : [...prev, language]
    ))
  }

  const handleImageSelected = (event) => {
    const file = event.target.files?.[0]
    if (!file) {
      return
    }

    setSelectedImageFile(file)
    setImagePreview(URL.createObjectURL(file))
    if (!formData.image_alt_text.trim()) {
      const fallbackAlt = formData.title.trim() || file.name.replace(/\.[^.]+$/, '')
      setFormData((prev) => ({
        ...prev,
        image_alt_text: fallbackAlt,
      }))
    }
  }

  const clearSelectedImage = () => {
    setSelectedImageFile(null)
    setImagePreview('')
    setFormData((prev) => ({
      ...prev,
      image_url: '',
      image_alt_text: '',
    }))
  }

  const updateTextField = (fieldName, nextValue, selectionStart, selectionEnd, ref) => {
    setFormData((prev) => ({
      ...prev,
      [fieldName]: nextValue,
    }))

    if (!ref?.current) {
      return
    }

    window.requestAnimationFrame(() => {
      ref.current.focus()
      ref.current.setSelectionRange(selectionStart, selectionEnd)
    })
  }

  const applyTextTool = (fieldName, ref, tool) => {
    const input = ref.current
    if (!input) {
      return
    }

    const currentValue = formData[fieldName] || ''
    const start = input.selectionStart ?? 0
    const end = input.selectionEnd ?? 0
    const selectedText = currentValue.slice(start, end)
    const safeSelection = selectedText || 'text'

    if (tool.type === 'wrap') {
      const replacement = `${tool.before}${safeSelection}${tool.after}`
      const nextValue = `${currentValue.slice(0, start)}${replacement}${currentValue.slice(end)}`
      const cursorStart = start + tool.before.length
      const cursorEnd = cursorStart + safeSelection.length
      updateTextField(fieldName, nextValue, cursorStart, cursorEnd, ref)
      return
    }

    if (tool.type === 'block') {
      const replacementMap = {
        heading: `<h2>${safeSelection}</h2>`,
        list: `<ul>\n  <li>${safeSelection}</li>\n</ul>`,
        paragraph: `<p>${safeSelection}</p>`,
      }
      const replacement = replacementMap[tool.block] || safeSelection
      const nextValue = `${currentValue.slice(0, start)}${replacement}${currentValue.slice(end)}`
      const cursorEnd = start + replacement.length
      updateTextField(fieldName, nextValue, cursorEnd, cursorEnd, ref)
      return
    }

    if (tool.type === 'insert' && tool.insert === 'link') {
      const url = window.prompt('Enter a URL', 'https://')
      if (!url) {
        return
      }
      const label = selectedText || window.prompt('Link text', 'Read more') || 'Read more'
      const replacement = `<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`
      const nextValue = `${currentValue.slice(0, start)}${replacement}${currentValue.slice(end)}`
      const cursorEnd = start + replacement.length
      updateTextField(fieldName, nextValue, cursorEnd, cursorEnd, ref)
      return
    }

    if (tool.type === 'insert' && tool.insert === 'image') {
      const url = window.prompt('Enter an image URL', 'https://')
      if (!url) {
        return
      }
      const alt = window.prompt('Alt text', selectedText || 'Blog image') || 'Blog image'
      const replacement = `<img src="${url}" alt="${alt}" />`
      const nextValue = `${currentValue.slice(0, start)}${replacement}${currentValue.slice(end)}`
      const cursorEnd = start + replacement.length
      updateTextField(fieldName, nextValue, cursorEnd, cursorEnd, ref)
    }
  }

  const renderEditorToolbar = (fieldName, ref) => (
    <div className="blogs-editor-surface-toolbar">
      {TEXT_TOOLBAR_ITEMS.map((tool, index) => (
        <React.Fragment key={tool.key}>
          {(tool.key === 'bold' || tool.key === 'bullet') && (
            <span className="blogs-editor-divider" aria-hidden="true"></span>
          )}
          <button
            type="button"
            className={`blogs-editor-tool ${tool.key === 'paragraph' ? 'blogs-editor-chip-button' : ''}`}
            onClick={() => applyTextTool(fieldName, ref, tool)}
            title={tool.label || tool.key}
            aria-label={tool.label || tool.key}
          >
            {tool.icon ? (
              <i className={`bi ${tool.icon}`}></i>
            ) : (
              <span className={tool.className || ''}>{tool.label}</span>
            )}
          </button>
          {index === 1 || index === 4 ? (
            <span className="blogs-editor-divider" aria-hidden="true"></span>
          ) : null}
        </React.Fragment>
      ))}
    </div>
  )

  const handleSubmit = async (event) => {
    event.preventDefault()

    try {
      setIsSaving(true)
      let imageUrl = formData.image_url || null
      const imageAltText = formData.image_alt_text.trim() || null

      if (selectedImageFile) {
        const base64Image = await fileToDataUrl(selectedImageFile)
        const uploadedImage = await apiClient.createImage({
          filename: `blogs/${Date.now()}-${selectedImageFile.name}`,
          base_64: base64Image,
          size: selectedImageFile.size,
          alt_text: imageAltText,
        })
        imageUrl = uploadedImage?.url || imageUrl
      }

      const payload = {
        ...formData,
        image_url: imageUrl,
        image_alt_text: imageAltText,
        tags: formData.tags
          .split(',')
          .map((tag) => tag.trim())
          .filter(Boolean),
        target_stores: formData.target_stores.filter((store) => store !== formData.source_store),
        shopify_blog_handle: formData.shopify_blog_handle.trim() || null,
      }

      const selectedStoreCodes = [payload.source_store, ...payload.target_stores]
      const inferredTargetLanguages = selectedStoreCodes
        .map((storeCode) => ({
          DE: 'de',
          ES: 'es',
          FR: 'fr',
          IT: 'it',
          UK: 'en',
        }[storeCode]))
        .filter((language) => language && language !== payload.source_language)
      const selectedTargetLanguages = translateLanguages.length > 0
        ? translateLanguages
        : [...new Set(inferredTargetLanguages)]

      let savedBlog
      if (editingBlog) {
        savedBlog = await updateBlog(editingBlog.id, payload)
      } else {
        savedBlog = await createBlog(payload)
      }

      await syncBlog(savedBlog.id, {
        store_codes: selectedStoreCodes,
        target_languages: selectedTargetLanguages,
        blog_snapshot: payload,
      })
      closeModal()
    } catch (error) {
      console.error('Failed to save blog:', error)
    } finally {
      setIsSaving(false)
    }
  }

  const handleDelete = async (blog) => {
    if (!window.confirm(`Are you sure you want to delete "${blog.title}"?`)) {
      return
    }

    try {
      await deleteBlog(blog.id)
    } catch (error) {
      console.error('Failed to delete blog:', error)
    }
  }

  const getStoreLanguagesForBlog = (blog) => {
    const selectedStoreCodes = [blog.source_store, ...(blog.target_stores || [])]
    return [...new Set(
      selectedStoreCodes
        .map((storeCode) => ({
          DE: 'de',
          ES: 'es',
          FR: 'fr',
          IT: 'it',
          UK: 'en',
        }[storeCode]))
        .filter((language) => language && language !== blog.source_language)
    )]
  }

  const handleManualTranslate = async (blog) => {
    try {
      const targetLanguages = getStoreLanguagesForBlog(blog)
      if (targetLanguages.length === 0) {
        return
      }
      await translateBlog(blog.id, {
        target_languages: targetLanguages,
      })
    } catch (error) {
      console.error('Failed to translate blog manually:', error)
    }
  }

  const handleManualSync = async (blog) => {
    try {
      const selectedStoreCodes = [blog.source_store, ...(blog.target_stores || [])]
      const targetLanguages = getStoreLanguagesForBlog(blog)
      await syncBlog(blog.id, {
        store_codes: selectedStoreCodes,
        target_languages: targetLanguages,
      })
    } catch (error) {
      console.error('Failed to sync blog manually:', error)
    }
  }

  const renderSyncDetails = (blog) => {
    const syncEntries = Object.entries(blog.sync_map || {})

    if (syncEntries.length === 0) {
      return <span className="text-muted small">Not synced</span>
    }

    return (
      <div className="d-flex flex-column gap-2">
        {syncEntries.map(([storeCode, syncInfo]) => (
          <div key={storeCode} className="border rounded p-2 small">
            <div className="d-flex align-items-center justify-content-between gap-2 mb-1">
              <strong>{storeCode}</strong>
              <Badge
                bg={SYNC_STATUS_VARIANTS[syncInfo.status === 'failed' ? 'failed' : 'done'] || 'secondary'}
              >
                {syncInfo.status === 'failed' ? 'failed' : 'done'}
              </Badge>
            </div>
          </div>
        ))}
      </div>
    )
  }

  const handlePreview = useMemo(
    () => buildHandlePreview(formData.title, formData.shopify_blog_handle),
    [formData.title, formData.shopify_blog_handle]
  )

  const selectedTargetStores = STORE_OPTIONS.filter(
    (storeCode) => storeCode !== formData.source_store
  )

  const availableTranslateLanguages = supportedLanguages.filter(
    (language) => language !== formData.source_language
  )

  const renderEditor = () => (
    <div id="blogs-editor-page">
      <div className="blogs-editor-toolbar mb-4">
        <div className="d-flex align-items-center gap-2 flex-wrap">
          <Button variant="link" className="blogs-editor-back p-0" onClick={closeModal}>
            <i className="bi bi-chevron-left me-1"></i>
            Back to blogs
          </Button>
          <span className="text-muted">/</span>
          <h2 className="mb-0">
            <i className="bi bi-journal-text me-2"></i>
            {editingBlog ? 'Edit blog post' : 'Add blog post'}
          </h2>
        </div>
        <div className="d-flex align-items-center gap-2 flex-wrap">
          <Button variant="outline-secondary" onClick={closeModal}>
            Cancel
          </Button>
          <Button variant="primary" onClick={handleSubmit} disabled={isSaving}>
            {isSaving ? 'Saving, translating and syncing...' : editingBlog ? 'Save changes' : 'Save'}
          </Button>
        </div>
      </div>

      <Form onSubmit={handleSubmit}>
        <Row className="g-4 align-items-start">
          <Col xl={8}>
            <Card className="blogs-editor-card mb-4">
              <Card.Body>
                <Form.Group>
                  <Form.Label>Title</Form.Label>
                  <Form.Control
                    name="title"
                    value={formData.title}
                    onChange={handleChange}
                    placeholder="e.g., Blog about your latest products or deals"
                    required
                  />
                </Form.Group>

                <Form.Group className="mt-4">
                  <Form.Label>Content</Form.Label>
                  <div className="blogs-editor-surface">
                    {renderEditorToolbar('content', contentEditorRef)}
                    <Form.Control
                      ref={contentEditorRef}
                      as="textarea"
                      rows={16}
                      name="content"
                      value={formData.content}
                      onChange={handleChange}
                      className="blogs-editor-textarea"
                      placeholder="Write the blog content here. Use a blank line between paragraphs."
                      required
                    />
                  </div>
                  <Form.Text className="text-muted">
                    Write the blog in normal text. The system will format it for Shopify automatically.
                  </Form.Text>
                </Form.Group>
              </Card.Body>
            </Card>

            <Card className="blogs-editor-card mb-4">
              <Card.Body>
                <div className="d-flex justify-content-between align-items-start mb-3">
                  <div>
                    <h5 className="mb-1">Excerpt</h5>
                    <p className="text-muted mb-0">
                      Add a summary of the post to appear on your blog and in sync previews.
                    </p>
                  </div>
                  <i className="bi bi-pencil text-muted"></i>
                </div>
                <div className="mb-3">
                  {renderEditorToolbar('excerpt', excerptEditorRef)}
                </div>
                <Form.Control
                  ref={excerptEditorRef}
                  as="textarea"
                  rows={4}
                  name="excerpt"
                  value={formData.excerpt}
                  onChange={handleChange}
                  placeholder="Add a summary of the post."
                />
              </Card.Body>
            </Card>

            <Card className="blogs-editor-card">
              <Card.Body>
                <div className="d-flex justify-content-between align-items-start mb-3">
                  <div>
                    <h5 className="mb-1">Search engine listing</h5>
                    <p className="text-muted mb-0">
                      Control the article handle preview used when syncing to Shopify.
                    </p>
                  </div>
                  <i className="bi bi-search text-muted"></i>
                </div>
                <div className="blogs-seo-preview mb-3">
                  <div className="blogs-seo-title">{formData.title || 'Your blog title'}</div>
                  <div className="blogs-seo-link">/blogs/{handlePreview}</div>
                  <div className="blogs-seo-description">
                    {formData.excerpt || 'Your excerpt preview will appear here.'}
                  </div>
                </div>
                <Form.Group>
                  <Form.Label>Shopify article handle</Form.Label>
                  <Form.Control
                    name="shopify_blog_handle"
                    value={formData.shopify_blog_handle}
                    onChange={handleChange}
                  />
                  <Form.Text className="text-muted">
                    Generated from the title automatically. It uses up to 8 words so the URL stays readable.
                  </Form.Text>
                </Form.Group>
              </Card.Body>
            </Card>
          </Col>

          <Col xl={4}>
            <Card className="blogs-editor-card mb-4">
              <Card.Body>
                <div className="d-flex justify-content-between align-items-start mb-3">
                  <h5 className="mb-0">Visibility</h5>
                  <i className="bi bi-eye text-muted"></i>
                </div>
                <div className="d-flex flex-column gap-3">
                  <Form.Check
                    type="radio"
                    id="blog-visible"
                    name="visibility"
                    label="Visible"
                    checked={formData.is_published}
                    onChange={() =>
                      setFormData((prev) => ({ ...prev, is_published: true }))
                    }
                  />
                  <Form.Check
                    type="radio"
                    id="blog-hidden"
                    name="visibility"
                    label="Hidden"
                    checked={!formData.is_published}
                    onChange={() =>
                      setFormData((prev) => ({ ...prev, is_published: false }))
                    }
                  />
                </div>
              </Card.Body>
            </Card>

            <Card className="blogs-editor-card mb-4">
              <Card.Body>
                <div className="d-flex justify-content-between align-items-start mb-3">
                  <h5 className="mb-0">Image</h5>
                  <i className="bi bi-image text-muted"></i>
                </div>
                <div className="border rounded p-3 text-center mb-3">
                  {(imagePreview || formData.image_url) ? (
                    <div className="d-flex flex-column gap-3">
                      <img
                        src={imagePreview || formData.image_url}
                        alt={formData.image_alt_text || formData.title || 'Blog image'}
                        className="img-fluid rounded"
                        style={{ maxHeight: '220px', objectFit: 'cover' }}
                      />
                      <div className="d-flex justify-content-center gap-2 flex-wrap">
                        <Button as="label" variant="outline-primary" size="sm">
                          Replace image
                          <Form.Control
                            type="file"
                            accept="image/*"
                            className="d-none"
                            onChange={handleImageSelected}
                          />
                        </Button>
                        <Button variant="outline-danger" size="sm" onClick={clearSelectedImage}>
                          Remove image
                        </Button>
                      </div>
                    </div>
                  ) : (
                    <div className="d-flex flex-column align-items-center gap-3 py-3">
                      <Button as="label" variant="outline-primary">
                        Add image
                        <Form.Control
                          type="file"
                          accept="image/*"
                          className="d-none"
                          onChange={handleImageSelected}
                        />
                      </Button>
                      <div className="text-muted small">Upload a featured image for the Shopify article.</div>
                    </div>
                  )}
                </div>
                <Form.Group>
                  <Form.Label>Image alt text</Form.Label>
                  <Form.Control
                    name="image_alt_text"
                    value={formData.image_alt_text}
                    onChange={handleChange}
                    placeholder="Describe the image for accessibility"
                  />
                </Form.Group>
              </Card.Body>
            </Card>

            <Card className="blogs-editor-card mb-4">
              <Card.Body>
                <div className="d-flex justify-content-between align-items-start mb-3">
                  <h5 className="mb-0">Organization</h5>
                  <i className="bi bi-diagram-3 text-muted"></i>
                </div>
                <Form.Group className="mb-3">
                  <Form.Label>Author</Form.Label>
                  <Form.Control
                    name="author"
                    value={formData.author}
                    onChange={handleChange}
                  />
                </Form.Group>
                <Form.Group className="mb-3">
                  <Form.Label>Blog</Form.Label>
                  <Form.Control
                    name="shopify_blog_title"
                    value={formData.shopify_blog_title}
                    onChange={handleChange}
                  />
                </Form.Group>
                <Form.Group className="mb-3">
                  <Form.Label>Source store</Form.Label>
                  <Form.Select
                    name="source_store"
                    value={formData.source_store}
                    onChange={handleChange}
                  >
                    {STORE_OPTIONS.map((storeCode) => (
                      <option key={storeCode} value={storeCode}>{storeCode}</option>
                    ))}
                  </Form.Select>
                </Form.Group>
                <Form.Group className="mb-3">
                  <Form.Label>Source language</Form.Label>
                  <Form.Select
                    name="source_language"
                    value={formData.source_language}
                    onChange={handleChange}
                  >
                    {supportedLanguages.map((language) => (
                      <option key={language} value={language}>
                        {languageNames[language] || language}
                      </option>
                    ))}
                  </Form.Select>
                </Form.Group>
                <Form.Group>
                  <Form.Label>Tags</Form.Label>
                  <Form.Control
                    name="tags"
                    value={formData.tags}
                    onChange={handleChange}
                    placeholder="skin care, new, campaign"
                  />
                </Form.Group>
              </Card.Body>
            </Card>

            <Card className="blogs-editor-card mb-4">
              <Card.Body>
                <div className="d-flex justify-content-between align-items-start mb-3">
                  <h5 className="mb-0">Distribution</h5>
                  <i className="bi bi-globe2 text-muted"></i>
                </div>
                <Form.Group className="mb-4">
                  <Form.Label>Target stores</Form.Label>
                  <Form.Text className="d-block text-muted mb-2">
                    The source store keeps the original post. Selected target stores receive translated copies.
                  </Form.Text>
                  <div className="blogs-check-grid">
                    {selectedTargetStores.map((storeCode) => (
                      <Form.Check
                        key={storeCode}
                        type="checkbox"
                        id={`store-${storeCode}`}
                        label={storeCode}
                        checked={formData.target_stores.includes(storeCode)}
                        onChange={() => toggleStore(storeCode)}
                      />
                    ))}
                  </div>
                </Form.Group>
                <Form.Group>
                  <Form.Label>Translate into</Form.Label>
                  <Form.Text className="d-block text-muted mb-2">
                    Choose which languages to generate on save. If none are selected, the system uses only the languages required by the selected target stores.
                  </Form.Text>
                  <div className="blogs-check-grid">
                    {availableTranslateLanguages.map((language) => (
                      <Form.Check
                        key={language}
                        type="checkbox"
                        id={`translate-${language}`}
                        label={languageNames[language] || language}
                        checked={translateLanguages.includes(language)}
                        onChange={() => toggleTranslateLanguage(language)}
                      />
                    ))}
                  </div>
                </Form.Group>
              </Card.Body>
            </Card>

            {editingBlog && (
              <Card className="blogs-editor-card">
                <Card.Body>
                  <div className="d-flex justify-content-between align-items-start mb-3">
                    <h5 className="mb-0">Shopify sync</h5>
                    <i className="bi bi-arrow-repeat text-muted"></i>
                  </div>
                  {renderSyncDetails(editingBlog)}
                </Card.Body>
              </Card>
            )}
          </Col>
        </Row>
      </Form>
    </div>
  )

  return (
    <Container fluid className="mt-3">
      {showModal ? (
        renderEditor()
      ) : (
        <>
      <Row>
        <Col xs={12}>
          <div className="d-flex justify-content-between align-items-center mb-3">
            <h2>
              <i className="bi bi-journal-richtext me-2"></i>
              Blogs
            </h2>
            {canEdit && (
              <Button variant="primary" onClick={openCreateModal}>
                <i className="bi bi-plus me-1"></i>
                Create Blog
              </Button>
            )}
          </div>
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
                  <p className="mt-3 text-muted">Loading blogs...</p>
                </div>
              ) : (
                <div className="table-responsive blogs-table-responsive">
                  <Table striped hover className="blogs-table">
                    <thead>
                      <tr>
                        <th>Title</th>
                        <th>Source</th>
                        <th>Targets</th>
                        <th>Translations</th>
                        <th>Sync Status</th>
                        <th>Updated</th>
                        <th className="blogs-actions-column">Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {sortedBlogs.length === 0 ? (
                        <tr>
                          <td colSpan={7} className="text-center py-4 text-muted">
                            No blogs found
                          </td>
                        </tr>
                      ) : (
                        sortedBlogs.map((blog) => (
                          <tr key={blog.id}>
                            <td>
                              <div className="fw-semibold">{blog.title}</div>
                              {blog.excerpt && (
                                <div className="text-muted small">
                                  {blog.excerpt.length > 90
                                    ? `${blog.excerpt.slice(0, 90)}...`
                                    : blog.excerpt}
                                </div>
                              )}
                            </td>
                            <td>
                              <Badge bg="secondary" className="me-1">{blog.source_store}</Badge>
                              <span className="small text-muted">
                                {languageNames[blog.source_language] || blog.source_language}
                              </span>
                            </td>
                            <td>
                              <div className="d-flex flex-wrap gap-1">
                                {(blog.target_stores || []).map((storeCode) => (
                                  <Badge key={storeCode} bg="info">{storeCode}</Badge>
                                ))}
                              </div>
                            </td>
                            <td>
                              <div className="d-flex flex-wrap gap-1">
                                {Object.keys(blog.translations || {}).length === 0 ? (
                                  <span className="text-muted small">None</span>
                                ) : (
                                  Object.keys(blog.translations || {}).map((language) => (
                                    <Badge key={language} bg="success">
                                      {languageNames[language] || language}
                                    </Badge>
                                  ))
                                )}
                              </div>
                            </td>
                            <td>
                              {renderSyncDetails(blog)}
                            </td>
                            <td>{blog.updated_at ? new Date(blog.updated_at).toLocaleString() : '-'}</td>
                            <td className="blogs-actions-column">
                              <div className="d-flex gap-1 justify-content-end flex-nowrap blogs-action-buttons">
                                {canEdit && (
                                  <>
                                    <Button
                                      variant="outline-primary"
                                      size="sm"
                                      onClick={() => openEditModal(blog)}
                                    >
                                      <i className="bi bi-pencil"></i>
                                    </Button>
                                    <Button
                                      variant="outline-success"
                                      size="sm"
                                      onClick={() => handleManualTranslate(blog)}
                                      title="Translate blog"
                                    >
                                      <i className="bi bi-translate"></i>
                                    </Button>
                                    <Button
                                      variant="outline-info"
                                      size="sm"
                                      onClick={() => handleManualSync(blog)}
                                      title="Sync blog"
                                    >
                                      <i className="bi bi-arrow-repeat"></i>
                                    </Button>
                                    <Button
                                      variant="outline-danger"
                                      size="sm"
                                      onClick={() => handleDelete(blog)}
                                      title="Delete blog"
                                    >
                                      <i className="bi bi-trash"></i>
                                    </Button>
                                  </>
                                )}
                              </div>
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </Table>
                </div>
              )}
            </Card.Body>
          </Card>
        </Col>
      </Row>
        </>
      )}
    </Container>
  )
}

export default Blogs
