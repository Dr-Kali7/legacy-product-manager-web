import React, { useState, useEffect, useRef } from 'react'
import { Modal, Button, Form, Alert, Row, Col } from 'react-bootstrap'
import apiClient from '../../services/api'
import { useApp } from '../../contexts/AppContext'

const MAX_ECOMMERCE_IMAGES = 7

const withCacheBuster = (url) => apiClient.addCacheBuster(url)

function EcommerceImagesModal({ 
  show, 
  onHide, 
  productSku,
  ecommerceImages, // Array of {url, alt_text} objects
  onImagesChange,
  onImageDelete,
}) {
  const { showToast, showLoading, hideLoading } = useApp()
  const [currentImages, setCurrentImages] = useState([])
  const [newImageFiles, setNewImageFiles] = useState([])
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [loading, setLoading] = useState(false)
  const fileInputRef = useRef(null)

  useEffect(() => {
    if (show) {
      setCurrentImages(ecommerceImages || [])
      setNewImageFiles([])
      setError('')
      setSuccess('')
    }
  }, [show, ecommerceImages])

  const totalImages = currentImages.length + newImageFiles.length
  const canAddMore = totalImages < MAX_ECOMMERCE_IMAGES

  const handleFileSelect = (e) => {
    const files = Array.from(e.target.files || [])
    const remainingSlots = MAX_ECOMMERCE_IMAGES - totalImages

    if (files.length > remainingSlots) {
      setError(`You can only add ${remainingSlots} more image(s). Maximum is ${MAX_ECOMMERCE_IMAGES}.`)
    }

    const filesToAdd = files.slice(0, remainingSlots)
    const validFiles = filesToAdd.filter(file => {
      if (!file.type.startsWith('image/')) {
        setError(`${file.name} is not a valid image`)
        return false
      }
      if (file.size > 10 * 1024 * 1024) {
        setError(`${file.name} is too large. Maximum size is 10MB`)
        return false
      }
      return true
    })

    if (validFiles.length > 0) {
      const newImages = validFiles.map(file => ({
        file,
        alt_text: '',
        isNew: true,
        previewUrl: URL.createObjectURL(file)
      }))
      setNewImageFiles([...newImageFiles, ...newImages])
      setSuccess(`${validFiles.length} image(s) added`)
      setTimeout(() => setSuccess(''), 3000)
    }
    e.target.value = ''
  }

  const handleAltTextChange = (index, isNew, value) => {
    if (isNew) {
      const updated = [...newImageFiles]
      updated[index].alt_text = value
      setNewImageFiles(updated)
    } else {
      const updated = [...currentImages]
      updated[index] = { ...updated[index], alt_text: value }
      setCurrentImages(updated)
    }
  }

  const handleDeleteImage = (index, isNew) => {
    if (isNew) {
      URL.revokeObjectURL(newImageFiles[index].previewUrl)
      setNewImageFiles(newImageFiles.filter((_, i) => i !== index))
      setSuccess('Image removed')
    } else {
      const imageToDelete = currentImages[index]
      if (window.confirm('Are you sure you want to delete this image?')) {
        // Mark for deletion on save
        if (imageToDelete.url) {
          onImageDelete(imageToDelete.url)
        }
        setCurrentImages(currentImages.filter((_, i) => i !== index))
        setSuccess('Image marked for deletion')
      }
    }
    setTimeout(() => setSuccess(''), 3000)
  }

  const handleReorderImage = (index, direction) => {
    const newIndex = direction === 'up' ? index - 1 : index + 1
    if (newIndex < 0 || newIndex >= currentImages.length) return

    const updated = [...currentImages]
    const temp = updated[index]
    updated[index] = updated[newIndex]
    updated[newIndex] = temp
    setCurrentImages(updated)
  }

  const fileToBase64 = (file) => {
    return new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(reader.result)
      reader.onerror = reject
      reader.readAsDataURL(file)
    })
  }

  const handleSave = async () => {
    try {
      setLoading(true)
      
      let updatedImages = [...currentImages]

      if (newImageFiles.length > 0 && productSku) {
        showLoading('Uploading images...')
        for (const newImage of newImageFiles) {
          const base64Image = await fileToBase64(newImage.file)
          const uploadResponse = await apiClient.uploadProductPrimaryImage(productSku, base64Image)
          if (uploadResponse?.uploaded_url) {
            updatedImages.push({
              url: uploadResponse.uploaded_url,
              alt_text: newImage.alt_text || null
            })
          }
        }
      }

      newImageFiles.forEach(img => {
        if (img.previewUrl) URL.revokeObjectURL(img.previewUrl)
      })

      // Persist to Firestore so images survive a page reload
      if (productSku) {
        await apiClient.updateProduct(productSku, {
          ecommerce_images: updatedImages.map((img) => ({ url: img.url, alt_text: img.alt_text ?? null })),
          lang: 'en',
        })
      }

      onImagesChange(updatedImages)

      apiClient.clearCache()
      showToast('Images updated successfully', 'success')
      onHide()
    } catch (error) {
      console.error('Failed to save images:', error)
      showToast(error.message || 'Failed to save images', 'error')
    } finally {
      setLoading(false)
      hideLoading()
    }
  }

  const handleClose = () => {
    newImageFiles.forEach(img => {
      if (img.previewUrl) URL.revokeObjectURL(img.previewUrl)
    })
    onHide()
  }

  return (
    <Modal show={show} onHide={handleClose} size="lg">
      <Modal.Header closeButton>
        <Modal.Title>
          <i className="bi bi-images me-2"></i>
          Manage E-commerce Images
        </Modal.Title>
      </Modal.Header>
      <Modal.Body style={{ maxHeight: '70vh', overflowY: 'auto' }}>
        <div className="mb-4">
          <div className="d-flex justify-content-between align-items-center mb-3">
            <h6 className="mb-0">
              Images ({totalImages}/{MAX_ECOMMERCE_IMAGES})
            </h6>
            <Button
              variant="outline-primary"
              size="sm"
              onClick={() => fileInputRef.current?.click()}
              disabled={!canAddMore}
            >
              <i className="bi bi-upload me-1"></i> Add Images
            </Button>
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              multiple
              className="d-none"
              onChange={handleFileSelect}
            />
          </div>
          <p className="text-muted small mb-0">
            <i className="bi bi-info-circle me-1"></i>
            First image is the main product image. Add alt text for better SEO and accessibility.
          </p>
        </div>

        {error && (
          <Alert variant="danger" dismissible onClose={() => setError('')}>
            <i className="bi bi-exclamation-triangle me-1"></i> {error}
          </Alert>
        )}

        {success && (
          <Alert variant="success" dismissible onClose={() => setSuccess('')}>
            <i className="bi bi-check-circle me-1"></i> {success}
          </Alert>
        )}

        <div className="mb-3">
          {currentImages.length === 0 && newImageFiles.length === 0 ? (
            <div className="text-muted text-center py-5 border rounded">
              <i className="bi bi-images" style={{ fontSize: '3rem' }}></i>
              <p className="mb-0 mt-2">No e-commerce images</p>
              <p className="small mb-0">Click "Add Images" to upload</p>
            </div>
          ) : (
            <div className="border rounded p-3">
              {currentImages.map((image, index) => (
                <div key={`existing-${index}`} className="mb-3 pb-3 border-bottom">
                  <Row className="align-items-start">
                    <Col xs={3} md={2}>
                      <div className="position-relative">
                        {index === 0 && (
                          <span className="badge bg-primary position-absolute" style={{ top: '-8px', left: '4px', fontSize: '0.65rem', zIndex: 1 }}>
                            Main
                          </span>
                        )}
                        <img
                          src={withCacheBuster(image.url)}
                          alt={image.alt_text || `Image ${index + 1}`}
                          className="img-thumbnail"
                          style={{ width: '100%', height: '80px', objectFit: 'cover', cursor: 'pointer' }}
                          onClick={() => window.open(withCacheBuster(image.url), '_blank')}
                        />
                      </div>
                    </Col>
                    <Col xs={6} md={7}>
                      <Form.Group>
                        <Form.Label className="small mb-1">Alt Text</Form.Label>
                        <Form.Control
                          type="text"
                          size="sm"
                          value={image.alt_text || ''}
                          onChange={(e) => handleAltTextChange(index, false, e.target.value)}
                          placeholder="Describe this image for accessibility..."
                        />
                        <Form.Text className="text-muted" style={{ fontSize: '0.7rem' }}>
                          {image.alt_text ? `${image.alt_text.length}/125 chars` : 'No alt text'}
                        </Form.Text>
                      </Form.Group>
                    </Col>
                    <Col xs={3} md={3} className="text-end">
                      <div className="btn-group-vertical btn-group-sm">
                        <Button
                          variant="outline-secondary"
                          size="sm"
                          onClick={() => handleReorderImage(index, 'up')}
                          disabled={index === 0}
                          title="Move up"
                        >
                          <i className="bi bi-arrow-up"></i>
                        </Button>
                        <Button
                          variant="outline-secondary"
                          size="sm"
                          onClick={() => handleReorderImage(index, 'down')}
                          disabled={index === currentImages.length - 1}
                          title="Move down"
                        >
                          <i className="bi bi-arrow-down"></i>
                        </Button>
                        <Button
                          variant="outline-danger"
                          size="sm"
                          onClick={() => handleDeleteImage(index, false)}
                          title="Delete image"
                        >
                          <i className="bi bi-trash"></i>
                        </Button>
                      </div>
                    </Col>
                  </Row>
                </div>
              ))}

              {newImageFiles.map((image, index) => (
                <div key={`new-${index}`} className="mb-3 pb-3 border-bottom">
                  <Row className="align-items-start">
                    <Col xs={3} md={2}>
                      <div className="position-relative">
                        <span className="badge bg-warning position-absolute" style={{ top: '-8px', left: '4px', fontSize: '0.65rem', zIndex: 1 }}>
                          New
                        </span>
                        <img
                          src={image.previewUrl}
                          alt={image.alt_text || `New image ${index + 1}`}
                          className="img-thumbnail"
                          style={{ width: '100%', height: '80px', objectFit: 'cover', cursor: 'pointer' }}
                          onClick={() => window.open(image.previewUrl, '_blank')}
                        />
                      </div>
                    </Col>
                    <Col xs={6} md={7}>
                      <Form.Group>
                        <Form.Label className="small mb-1">Alt Text</Form.Label>
                        <Form.Control
                          type="text"
                          size="sm"
                          value={image.alt_text || ''}
                          onChange={(e) => handleAltTextChange(index, true, e.target.value)}
                          placeholder="Describe this image for accessibility..."
                        />
                        <Form.Text className="text-muted" style={{ fontSize: '0.7rem' }}>
                          {image.alt_text ? `${image.alt_text.length}/125 chars` : 'No alt text'} • {image.file.name}
                        </Form.Text>
                      </Form.Group>
                    </Col>
                    <Col xs={3} md={3} className="text-end">
                      <Button
                        variant="outline-danger"
                        size="sm"
                        onClick={() => handleDeleteImage(index, true)}
                        title="Remove image"
                      >
                        <i className="bi bi-trash"></i>
                      </Button>
                    </Col>
                  </Row>
                </div>
              ))}
            </div>
          )}
        </div>
      </Modal.Body>
      <Modal.Footer>
        <Button variant="secondary" onClick={handleClose} disabled={loading}>
          Cancel
        </Button>
        <Button variant="primary" onClick={handleSave} disabled={loading}>
          {loading ? 'Saving...' : 'Save Changes'}
        </Button>
      </Modal.Footer>
    </Modal>
  )
}

export default EcommerceImagesModal

