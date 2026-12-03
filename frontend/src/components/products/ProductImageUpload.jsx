import React, { useRef, useState } from 'react'
import { Row, Col, Button } from 'react-bootstrap'
import apiClient from '../../services/api'
import CameraModal from '../modals/CameraModal'

const MAX_ECOMMERCE_IMAGES = 7

const withCacheBuster = (url) => apiClient.addCacheBuster(url)

function ProductImageUpload({
  ecommerceImages, // Array of {url, alt_text} objects
  logisticsImageFiles,
  logisticsImageUrls,
  onLogisticsImagesChange,
  onLogisticsImageUrlsChange,
  onImageDelete,
  onEcommerceImagesClick, // Callback to open the modal
  isNewProduct = false, // Flag to hide ecommerce images for new products
}) {
  const [showCameraModal, setShowCameraModal] = useState(false)
  const fileInputRef = useRef(null)

  const handleFileSelect = (e) => {
    const selected = Array.from(e.target.files || [])
    if (selected.length > 0) {
      onLogisticsImagesChange([...logisticsImageFiles, ...selected])
    }
    e.target.value = ''
  }

  const handleCameraCapture = async (imageDataOrArray) => {
    // Handle both single image and array of images
    const images = Array.isArray(imageDataOrArray) ? imageDataOrArray : [imageDataOrArray]

    const newFiles = await Promise.all(
      images.map(async (imageData, index) => {
        const blob = await fetch(imageData).then(r => r.blob())
        return new File([blob], `camera-${Date.now()}-${index}.jpg`, { type: 'image/jpeg' })
      })
    )

    onLogisticsImagesChange([...logisticsImageFiles, ...newFiles])
  }

  const removeLogisticsImage = (index, isExisting) => {
    if (isExisting) {
      const url = logisticsImageUrls[index]
      onImageDelete(url)
      onLogisticsImageUrlsChange(logisticsImageUrls.filter((_, i) => i !== index))
    } else {
      onLogisticsImagesChange(logisticsImageFiles.filter((_, i) => i !== index))
    }
  }

  return (
    <>
      <Row>
        {!isNewProduct && (
          <Col md={6}>
            <div className="mb-3">
              <label className="form-label mb-2">
                E-commerce Images <span className="text-muted small">({ecommerceImages.length}/{MAX_ECOMMERCE_IMAGES})</span>
              </label>
              <p className="text-muted small mb-2">
                <i className="bi bi-info-circle me-1"></i>
                Click to manage images and edit alt texts.
              </p>
              <div
                className="ecommerce-images-preview d-flex flex-wrap gap-2"
                onClick={onEcommerceImagesClick}
                style={{ 
                  cursor: 'pointer', 
                  border: '2px dashed var(--border-color, #dee2e6)', 
                  borderRadius: '8px', 
                  padding: '12px',
                  minHeight: '120px',
                  transition: 'border-color 0.2s, background-color 0.2s'
                }}
                onMouseEnter={(e) => {
                  e.currentTarget.style.borderColor = 'var(--primary-color, #0d6efd)'
                  e.currentTarget.style.backgroundColor = 'rgba(13, 110, 253, 0.05)'
                }}
                onMouseLeave={(e) => {
                  e.currentTarget.style.borderColor = 'var(--border-color, #dee2e6)'
                  e.currentTarget.style.backgroundColor = 'transparent'
                }}
              >
                {ecommerceImages.map((image, index) => (
                  <div 
                    key={`existing-${index}`} 
                    className={`ecommerce-image-item ${index === 0 ? 'primary' : ''}`}
                    style={{ position: 'relative' }}
                  >
                    {index === 0 && (
                      <span className="badge bg-primary position-absolute" style={{ top: '-8px', left: '4px', fontSize: '0.65rem', zIndex: 1 }}>
                        Main
                      </span>
                    )}
                    <img
                      src={withCacheBuster(image.url)}
                      alt={image.alt_text || `E-commerce ${index + 1}`}
                      style={{ width: '100px', height: '100px', objectFit: 'cover', cursor: 'pointer', borderRadius: '4px' }}
                    />
                  </div>
                ))}
                {ecommerceImages.length === 0 && (
                  <div className="ecommerce-images-empty-placeholder d-flex flex-column align-items-center justify-content-center w-100">
                    <i className="bi bi-images" style={{ fontSize: '2rem', opacity: 0.5 }}></i>
                    <p className="mb-0 small text-muted">Click to manage e-commerce images</p>
                  </div>
                )}
              </div>
            </div>
          </Col>
        )}
        <Col md={isNewProduct ? 12 : 6}>
          <div className="mb-3">
            <label className="form-label mb-2">
              Logistics Images
            </label>
            <div className="mb-2 d-flex gap-2 flex-wrap">
              <Button
                variant="outline-success"
                size="sm"
                onClick={() => setShowCameraModal(true)}
              >
                <i className="bi bi-camera me-1"></i> Take Photo
              </Button>
              <Button
                variant="outline-primary"
                size="sm"
                onClick={() => fileInputRef.current?.click()}
              >
                <i className="bi bi-upload me-1"></i> Upload Files
              </Button>
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                multiple
                style={{ display: 'none' }}
                onChange={handleFileSelect}
              />
            </div>
            <p className="text-muted small mb-2">
              <i className="bi bi-info-circle me-1"></i>
              Take photos or upload images from device. For logistics and internal use only.
            </p>
            <div className="logistics-images-preview d-flex flex-wrap gap-2">
            {logisticsImageUrls.map((url, index) => (
              <div key={`existing-${index}`} className="logistics-image-item" style={{ position: 'relative' }}>
                <img
                  src={withCacheBuster(url)}
                  alt={`Logistics ${index + 1}`}
                  style={{ width: '100px', height: '100px', objectFit: 'cover', cursor: 'pointer', borderRadius: '4px' }}
                  onClick={() => window.open(withCacheBuster(url), '_blank')}
                />
                <Button
                  variant="danger"
                  size="sm"
                  style={{ position: 'absolute', top: 0, right: 0 }}
                  onClick={() => removeLogisticsImage(index, true)}
                >
                  <i className="bi bi-x"></i>
                </Button>
              </div>
            ))}
            {logisticsImageFiles.map((file, index) => (
              <div key={`new-${index}`} className="logistics-image-item" style={{ position: 'relative' }}>
                <img
                  src={URL.createObjectURL(file)}
                  alt={`New ${index + 1}`}
                  style={{ width: '100px', height: '100px', objectFit: 'cover', cursor: 'pointer', borderRadius: '4px' }}
                  onClick={() => window.open(URL.createObjectURL(file), '_blank')}
                />
                <Button
                  variant="danger"
                  size="sm"
                  style={{ position: 'absolute', top: 0, right: 0 }}
                  onClick={() => removeLogisticsImage(index, false)}
                >
                  <i className="bi bi-x"></i>
                </Button>
              </div>
            ))}
            {logisticsImageUrls.length === 0 && logisticsImageFiles.length === 0 && (
              <div className="logistics-images-empty-placeholder">
                <i className="bi bi-box-seam"></i>
                <p className="mb-0 small">No logistics images</p>
              </div>
            )}
            </div>
          </div>
        </Col>
      </Row>
    <CameraModal
      show={showCameraModal}
      onHide={() => setShowCameraModal(false)}
      onCapture={handleCameraCapture}
    />
    </>
  )
}

export default ProductImageUpload
