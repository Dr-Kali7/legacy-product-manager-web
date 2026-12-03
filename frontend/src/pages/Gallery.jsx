import React, { useState, useEffect } from 'react'
import { Container, Row, Col, Button, Card, Form, Modal, Pagination, Table } from 'react-bootstrap'
import useImages from '../hooks/useImages'
import { useApp } from '../contexts/AppContext'
import { useAuth } from '../contexts/AuthContext'
import apiClient from '../services/api'

function Gallery() {
  const {
    images,
    loading,
    searchTerm,
    setSearchTerm,
    createImage,
    updateImage,
    renameImageByUrl,
    deleteImage,
    syncFirebaseAndShopify,
  } = useImages()

  const { showToast } = useApp()
  const { hasPermission } = useAuth()
  
  // Role-based permissions
  // super_admin: view, add, edit, delete
  // editor: view, add (no edit, delete)
  // contributor: view, edit (no add, delete)
  // viewer: view only
  const canAdd = hasPermission('super_admin') || hasPermission('editor')
  const canEdit = hasPermission('super_admin') || hasPermission('contributor')
  const canDelete = hasPermission('super_admin')

  const [showCreateModal, setShowCreateModal] = useState(false)
  const [showEditModal, setShowEditModal] = useState(false)
  const [showSyncConfirmModal, setShowSyncConfirmModal] = useState(false)
  const [selectedImage, setSelectedImage] = useState(null)
  
  const [createFormData, setCreateFormData] = useState({
    filename: '',
    alt_text: '',
    base_64: '',
  })
  const [createImageFile, setCreateImageFile] = useState(null)
  const [createImagePreview, setCreateImagePreview] = useState(null)
  const [createFileExtension, setCreateFileExtension] = useState('')

  const [editFormData, setEditFormData] = useState({
    filename: '',
    alt_text: '',
  })
  const [editFileExtension, setEditFileExtension] = useState('')

  const [currentPage, setCurrentPage] = useState(1)
  const itemsPerPage = 25

  const getDisplayImageUrl = (image) => image?.shopify_url || image?.url || ''

  const formatDate = (dateString) => {
    if (!dateString) return 'N/A'
    try {
      const date = new Date(dateString)
      const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
      return `${months[date.getMonth()]} ${date.getDate()}`
    } catch (e) {
      return 'N/A'
    }
  }

  const getFilenameParts = (filename) => {
    if (!filename) return { name: 'Untitled', extension: '' }
    if (filename.includes('.')) {
      const lastDotIndex = filename.lastIndexOf('.')
      return {
        name: filename.substring(0, lastDotIndex),
        extension: filename.substring(lastDotIndex + 1).toUpperCase()
      }
    }
    return { name: filename, extension: '' }
  }

  const formatFileSize = (bytes) => {
    if (!bytes || bytes === 0) return 'N/A'
    if (bytes < 1024) return bytes + ' B'
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(2) + ' KB'
    return (bytes / (1024 * 1024)).toFixed(2) + ' MB'
  }

  useEffect(() => {
    setCurrentPage(1)
  }, [searchTerm])

  const totalPages = Math.ceil(images.length / itemsPerPage)
  const startIndex = (currentPage - 1) * itemsPerPage
  const paginatedImages = images.slice(startIndex, startIndex + itemsPerPage)

  const getPageNumbers = () => {
    const pages = []
    const maxVisiblePages = 5
    let startPage = Math.max(1, currentPage - Math.floor(maxVisiblePages / 2))
    let endPage = Math.min(totalPages, startPage + maxVisiblePages - 1)
    
    if (endPage - startPage + 1 < maxVisiblePages) {
      startPage = Math.max(1, endPage - maxVisiblePages + 1)
    }
    
    for (let i = startPage; i <= endPage; i++) {
      pages.push(i)
    }
    return pages
  }

  const handleImageClick = (image) => {
    if (canEdit || canDelete) {
      setSelectedImage(image)

      const filename = image.filename || ''
      const extension = filename.includes('.') 
        ? '.' + filename.split('.').pop() 
        : ''
      const nameWithoutExt = filename.includes('.') 
        ? filename.substring(0, filename.lastIndexOf('.')) 
        : filename
      
      setEditFileExtension(extension)
      setEditFormData({
        filename: nameWithoutExt,
        alt_text: image.alt_text || '',
      })
      setShowEditModal(true)
    }
  }

  const handleCreateImageChange = (e) => {
    const file = e.target.files[0]
    if (file) {
      if (!file.type.startsWith('image/')) {
        showToast('Please select a valid image file', 'error')
        return
      }

      setCreateImageFile(file)

      const extension = file.name.includes('.') ? '.' + file.name.split('.').pop() : ''
      const nameWithoutExt = file.name.includes('.')
        ? file.name.substring(0, file.name.lastIndexOf('.'))
        : file.name
      setCreateFileExtension(extension)
      setCreateFormData(prev => ({
        ...prev,
        filename: nameWithoutExt,
      }))

      const reader = new FileReader()
      reader.onload = (e) => {
        setCreateImagePreview(e.target.result)
        const base64 = e.target.result
        setCreateFormData(prev => ({
          ...prev,
          base_64: base64,
        }))
      }
      reader.readAsDataURL(file)
    }
  }

  const handleCreateFilenameChange = (e) => {
    const newFilename = e.target.value
    setCreateFormData(prev => ({
      ...prev,
      filename: newFilename,
    }))
  }

  const handleEditFilenameChange = (e) => {
    const newFilename = e.target.value
    setEditFormData(prev => ({
      ...prev,
      filename: newFilename,
    }))
  }

  const handleCreateSubmit = async (e) => {
    e.preventDefault()
    try {
      if (!createFormData.base_64 || !createFormData.filename) {
        showToast('Please select an image file', 'error')
        return
      }

      if (!createImageFile) {
        showToast('Please select an image file', 'error')
        return
      }

      const fullFilename = createFormData.filename + createFileExtension

      await createImage({
        filename: fullFilename,
        alt_text: createFormData.alt_text,
        base_64: createFormData.base_64,
        size: createImageFile.size,
      })

      setCreateFormData({
        filename: '',
        alt_text: '',
        base_64: '',
      })
      setCreateImageFile(null)
      setCreateImagePreview(null)
      setCreateFileExtension('')
      setShowCreateModal(false)
    } catch (error) {
      console.error('Failed to create image:', error)
    }
  }

  const handleEditSubmit = async (e) => {
    e.preventDefault()
    try {
      if (!selectedImage) return

      const fullFilename = editFormData.filename + editFileExtension
      const filenameChanged = fullFilename !== selectedImage.filename

      if (filenameChanged) {
        await renameImageByUrl({
          image_url: getDisplayImageUrl(selectedImage),
          filename: fullFilename,
          alt_text: editFormData.alt_text,
        })
      } else {
        await updateImage(selectedImage.id, {
          filename: fullFilename,
          alt_text: editFormData.alt_text,
        })
      }

      setShowEditModal(false)
      setSelectedImage(null)
    } catch (error) {
      console.error('Failed to update image:', error)
    }
  }

  const handleDelete = async () => {
    if (!selectedImage) return
    
    if (window.confirm(`Are you sure you want to delete image "${selectedImage.filename}"?`)) {
      try {
        await deleteImage(selectedImage.id)
        setShowEditModal(false)
        setSelectedImage(null)
      } catch (error) {
        console.error('Failed to delete image:', error)
      }
    }
  }

  const handleCreateModalClose = () => {
    setCreateFormData({
      filename: '',
      alt_text: '',
      base_64: '',
    })
    setCreateImageFile(null)
    setCreateImagePreview(null)
    setCreateFileExtension('')
    setShowCreateModal(false)
  }

  const handleEditModalClose = () => {
    setSelectedImage(null)
    setEditFormData({
      filename: '',
      alt_text: '',
    })
    setEditFileExtension('')
    setShowEditModal(false)
  }

  const handleSyncFirebaseAndShopify = () => {
    setShowSyncConfirmModal(true)
  }

  const handleConfirmSync = async () => {
    setShowSyncConfirmModal(false)
    try {
      await syncFirebaseAndShopify()
    } catch (error) {
      console.error('Failed to sync Firebase and Shopify:', error)
    }
  }

  return (
    <Container fluid className="mt-3">
      <Row>
        <Col xs={12}>
          <div className="mb-3">
            <h2>
              <i className="bi bi-images me-2"></i>
              Gallery
            </h2>
          </div>
        </Col>
      </Row>

      <Row className="mb-3">
        <Col xs={12} className="d-flex justify-content-end gap-2">
          {canDelete && (
            <Button variant="secondary" size="sm" onClick={handleSyncFirebaseAndShopify}>
              <i className="bi bi-arrow-repeat me-1"></i>
              Update Firebase from Shopify
            </Button>
          )}
          {canAdd && (
            <Button variant="primary" size="sm" onClick={() => setShowCreateModal(true)}>
              <i className="bi bi-plus me-1"></i>
              Upload Image
            </Button>
          )}
        </Col>
      </Row>

      <Row className="mb-3">
        <Col md={4}>
          <Form.Control
            type="text"
            placeholder="Search by filename, ID, alt text, or Shopify Image ID..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </Col>
      </Row>

      <Row>
        <Col xs={12}>
          <Card>
            <Card.Body className="p-0">
              {loading ? (
                <div className="text-center py-5">
                  <div className="spinner-border text-primary" role="status">
                    <span className="visually-hidden">Loading...</span>
                  </div>
                </div>
              ) : paginatedImages.length === 0 ? (
                <div className="text-center py-5">
                  <i className="bi bi-images" style={{ fontSize: '3rem', color: '#6c757d' }}></i>
                  <p className="text-muted mt-3 mb-0">
                    {searchTerm ? 'No images found matching your search' : 'No images in gallery'}
                  </p>
                </div>
              ) : (
                <>
                  <div className="table-responsive">
                    <Table hover className="mb-0">
                      <thead>
                        <tr>
                          <th style={{ width: '30%' }}>File name</th>
                          <th style={{ width: '20%' }}>Alt text</th>
                          <th style={{ width: '12%' }}>Date added</th>
                          <th style={{ width: '10%' }}>Size</th>
                          <th style={{ width: '18%' }}>Shopify Image ID</th>
                          {canDelete && (
                            <th style={{ width: '10%' }}>Actions</th>
                          )}
                        </tr>
                      </thead>
                      <tbody>
                        {paginatedImages.map((image) => {
                          const { name, extension } = getFilenameParts(image.filename)
                          return (
                            <tr
                              key={image.id}
                              style={{
                                cursor: canDelete ? 'pointer' : 'default',
                              }}
                              onClick={() => canDelete && handleImageClick(image)}
                              onMouseEnter={(e) => {
                                if (canDelete) {
                                  e.currentTarget.style.backgroundColor = '#f8f9fa'
                                }
                              }}
                              onMouseLeave={(e) => {
                                e.currentTarget.style.backgroundColor = ''
                              }}
                            >
                              <td>
                                <div className="d-flex align-items-center gap-2">
                                  <div
                                    style={{
                                      width: '40px',
                                      height: '40px',
                                      minWidth: '40px',
                                      borderRadius: '4px',
                                      overflow: 'hidden',
                                      backgroundColor: '#f8f9fa',
                                      display: 'flex',
                                      alignItems: 'center',
                                      justifyContent: 'center',
                                      flexShrink: 0,
                                    }}
                                  >
                                    {getDisplayImageUrl(image) ? (
                                      <img
                                        src={
                                          apiClient.addCacheBuster
                                            ? apiClient.addCacheBuster(getDisplayImageUrl(image))
                                            : getDisplayImageUrl(image)
                                        }
                                        alt={image.alt_text || image.filename}
                                        style={{
                                          width: '100%',
                                          height: '100%',
                                          objectFit: 'cover',
                                        }}
                                        onLoad={(e) => {
                                          if (e.target.nextSibling) {
                                            e.target.nextSibling.style.setProperty('display', 'none', 'important')
                                          }
                                        }}
                                        onError={(e) => {
                                          e.target.style.setProperty('display', 'none', 'important')
                                          if (e.target.nextSibling) {
                                            e.target.nextSibling.style.setProperty('display', 'flex', 'important')
                                          }
                                        }}
                                      />
                                    ) : null}
                                    <div
                                      className="d-flex align-items-center justify-content-center text-muted"
                                      ref={(el) => {
                                        if (el) {
                                          el.style.setProperty(
                                            'display',
                                            getDisplayImageUrl(image) ? 'none' : 'flex',
                                            'important'
                                          )
                                        }
                                      }}
                                      style={{
                                        width: '100%',
                                        height: '100%',
                                        fontSize: '1.2rem',
                                      }}
                                    >
                                      <i className="bi bi-image"></i>
                                    </div>
                                  </div>
                                  <div className="d-flex align-items-center gap-1" style={{ flex: 1, minWidth: 0 }}>
                                    <span className="text-truncate" style={{ flex: 1 }}>
                                      {name}
                                    </span>
                                    {extension && (
                                      <>
                                        <span className="text-muted">.</span>
                                        <span className="text-muted" style={{ flexShrink: 0 }}>
                                          {extension}
                                        </span>
                                      </>
                                    )}
                                  </div>
                                </div>
                              </td>
                              <td>
                                <span className="text-muted">
                                  {image.alt_text || '-'}
                                </span>
                              </td>
                              <td>
                                <span className="text-muted">
                                  {formatDate(image.created_at)}
                                </span>
                              </td>
                              <td>
                                <span className="text-muted">
                                  {image.size ? formatFileSize(image.size) : 'N/A'}
                                </span>
                              </td>
                              <td>
                                <span className="text-muted">
                                  {image.shopify_image_id || '-'}
                                </span>
                              </td>
                              {canDelete && (
                                <td>
                                  <div onClick={(e) => e.stopPropagation()}>
                                    <Button
                                      variant="link"
                                      size="sm"
                                      className="p-0"
                                      onClick={() => {
                                        if (window.confirm(`Are you sure you want to delete image "${image.filename}"?`)) {
                                          deleteImage(image.id)
                                        }
                                      }}
                                      style={{ textDecoration: 'none' }}
                                    >
                                      <i className="bi bi-trash text-danger"></i>
                                    </Button>
                                  </div>
                                </td>
                              )}
                            </tr>
                          )
                        })}
                      </tbody>
                    </Table>
                  </div>

                  {/* Pagination */}
                  {images.length > itemsPerPage && (
                    <div className="d-flex justify-content-between align-items-center p-3 border-top">
                      <small className="text-muted">
                        Showing {startIndex + 1}-{Math.min(startIndex + itemsPerPage, images.length)} of {images.length} images
                      </small>
                      <Pagination className="mb-0">
                        <Pagination.First
                          onClick={() => setCurrentPage(1)}
                          disabled={currentPage === 1}
                        />
                        <Pagination.Prev
                          onClick={() => setCurrentPage(prev => Math.max(1, prev - 1))}
                          disabled={currentPage === 1}
                        />
                        {getPageNumbers().map(page => (
                          <Pagination.Item
                            key={page}
                            active={page === currentPage}
                            onClick={() => setCurrentPage(page)}
                          >
                            {page}
                          </Pagination.Item>
                        ))}
                        <Pagination.Next
                          onClick={() => setCurrentPage(prev => Math.min(totalPages, prev + 1))}
                          disabled={currentPage === totalPages}
                        />
                        <Pagination.Last
                          onClick={() => setCurrentPage(totalPages)}
                          disabled={currentPage === totalPages}
                        />
                      </Pagination>
                    </div>
                  )}
                </>
              )}
            </Card.Body>
          </Card>
        </Col>
      </Row>

      {/* Create Image Modal */}
      <Modal show={showCreateModal} onHide={handleCreateModalClose} size="lg">
        <Modal.Header closeButton>
          <Modal.Title>Upload New Image</Modal.Title>
        </Modal.Header>
        <Form onSubmit={handleCreateSubmit}>
          <Modal.Body>
            <Form.Group className="mb-3">
              <Form.Label>Image File</Form.Label>
              <input
                type="file"
                accept="image/*"
                className="form-control"
                onChange={handleCreateImageChange}
                required
              />
              {createImagePreview && (
                <div className="mt-3">
                  <img
                    src={createImagePreview}
                    alt="Preview"
                    style={{
                      maxWidth: '100%',
                      maxHeight: '300px',
                      objectFit: 'contain',
                      border: '1px solid #dee2e6',
                      borderRadius: '4px',
                      padding: '0.5rem',
                    }}
                  />
                </div>
              )}
            </Form.Group>

            <Form.Group className="mb-3">
              <Form.Label>Filename</Form.Label>
              <div className="d-flex align-items-center">
                <Form.Control
                  type="text"
                  value={createFormData.filename}
                  onChange={handleCreateFilenameChange}
                  required
                  placeholder="Enter filename"
                  style={{ flex: 1 }}
                />
                {createFileExtension && (
                  <>
                    <span className="mx-2 text-muted" style={{ fontSize: '1.1rem' }}>.</span>
                    <Form.Control
                      type="text"
                      value={createFileExtension.substring(1)}
                      readOnly
                      style={{ 
                        width: '80px', 
                        backgroundColor: '#e9ecef',
                        cursor: 'not-allowed'
                      }}
                    />
                  </>
                )}
              </div>
            </Form.Group>

            <Form.Group className="mb-3">
              <Form.Label>Alt Text</Form.Label>
              <Form.Control
                type="text"
                value={createFormData.alt_text}
                onChange={(e) => setCreateFormData(prev => ({ ...prev, alt_text: e.target.value }))}
                placeholder="Enter alt text (optional)"
              />
            </Form.Group>
          </Modal.Body>
          <Modal.Footer>
            <Button variant="secondary" onClick={handleCreateModalClose}>
              Cancel
            </Button>
            <Button variant="primary" type="submit" disabled={!createFormData.base_64}>
              Upload Image
            </Button>
          </Modal.Footer>
        </Form>
      </Modal>

      {/* Edit Image Modal */}
      <Modal show={showEditModal} onHide={handleEditModalClose}>
        <Modal.Header closeButton>
          <Modal.Title>Edit Image</Modal.Title>
        </Modal.Header>
        <Form onSubmit={handleEditSubmit}>
          <Modal.Body>
            {selectedImage && (
              <>
                <div className="mb-3 text-center">
                  <img
                    src={
                      apiClient.addCacheBuster
                        ? apiClient.addCacheBuster(getDisplayImageUrl(selectedImage))
                        : getDisplayImageUrl(selectedImage)
                    }
                    alt={selectedImage.alt_text || selectedImage.filename}
                    style={{
                      maxWidth: '100%',
                      maxHeight: '300px',
                      objectFit: 'contain',
                      border: '1px solid #dee2e6',
                      borderRadius: '4px',
                      padding: '0.5rem',
                    }}
                    onError={(e) => {
                      e.target.style.display = 'none'
                    }}
                  />
                </div>

                <Form.Group className="mb-3">
                  <Form.Label>Filename</Form.Label>
                  <div className="d-flex align-items-center">
                    <Form.Control
                      type="text"
                      value={editFormData.filename}
                      onChange={handleEditFilenameChange}
                      style={{ flex: 1 }}
                    />
                    {editFileExtension && (
                      <>
                        <span className="mx-2 text-muted" style={{ fontSize: '1.1rem' }}>.</span>
                        <Form.Control
                          type="text"
                          value={editFileExtension.substring(1)}
                          readOnly
                          style={{ 
                            width: '80px', 
                            backgroundColor: '#e9ecef',
                            cursor: 'not-allowed'
                          }}
                        />
                      </>
                    )}
                  </div>
                </Form.Group>

                <Form.Group className="mb-3">
                  <Form.Label>Alt Text</Form.Label>
                  <Form.Control
                    type="text"
                    value={editFormData.alt_text}
                    onChange={(e) => setEditFormData(prev => ({ ...prev, alt_text: e.target.value }))}
                    placeholder="Enter alt text (optional)"
                  />
                </Form.Group>

                <Form.Group className="mb-3">
                  <Form.Label>Shopify Image ID</Form.Label>
                  <Form.Control
                    type="text"
                    value={selectedImage.shopify_image_id || ''}
                    readOnly
                    style={{ 
                      backgroundColor: '#e9ecef',
                      cursor: 'not-allowed'
                    }}
                  />
                </Form.Group>
              </>
            )}
          </Modal.Body>
          <Modal.Footer>
            {canDelete && (
              <Button
                variant="danger"
                onClick={handleDelete}
                className="me-auto"
              >
                <i className="bi bi-trash me-1"></i>
                Delete
              </Button>
            )}
            <Button variant="secondary" onClick={handleEditModalClose}>
              Cancel
            </Button>
            {canEdit && (
              <Button variant="primary" type="submit">
                Update
              </Button>
            )}
          </Modal.Footer>
        </Form>
      </Modal>

      {/* Sync Confirmation Modal */}
      <Modal show={showSyncConfirmModal} onHide={() => setShowSyncConfirmModal(false)}>
        <Modal.Header closeButton>
          <Modal.Title>Confirm Sync</Modal.Title>
        </Modal.Header>
        <Modal.Body>
          <div className="d-flex align-items-start gap-3">
            <i className="bi bi-exclamation-triangle text-warning" style={{ fontSize: '2rem' }}></i>
            <div>
              <p className="mb-2">
                Are you sure you want to update images in Firebase from Shopify?
              </p>
              <p className="text-warning mb-0">
                <strong>Warning:</strong> This operation can take up to a few minutes to complete.
              </p>
            </div>
          </div>
        </Modal.Body>
        <Modal.Footer>
          <Button variant="secondary" onClick={() => setShowSyncConfirmModal(false)}>
            Cancel
          </Button>
          <Button variant="primary" onClick={handleConfirmSync}>
            Confirm
          </Button>
        </Modal.Footer>
      </Modal>

    </Container>
  )
}

export default Gallery

