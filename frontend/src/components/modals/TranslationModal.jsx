import React, { useState, useEffect } from 'react'
import { Modal, Button, Form, Alert, ProgressBar } from 'react-bootstrap'
import apiClient from '../../services/api'
import { useApp } from '../../contexts/AppContext'
import { useSettings } from '../../contexts/SettingsContext'

function TranslationModal({ show, onHide }) {
  const { showToast, showLoading, hideLoading } = useApp()
  const { preferences } = useSettings()
  const [count, setCount] = useState(100)
  const [sourceLang, setSourceLang] = useState('fr')
  const [targetLang, setTargetLang] = useState('')
  const [languages, setLanguages] = useState([])
  const [languageNames, setLanguageNames] = useState({})
  const [loading, setLoading] = useState(false)
  const [taskId, setTaskId] = useState(null)
  const [taskStatus, setTaskStatus] = useState(null)
  const [progressInterval, setProgressInterval] = useState(null)

  useEffect(() => {
    if (show) {
      loadLanguages()
    }
    return () => {
      if (progressInterval) {
        clearInterval(progressInterval)
      }
    }
  }, [show])

  const loadLanguages = async () => {
    try {
      const response = await apiClient.getSupportedLanguages()
      if (response?.languages) {
        setLanguages(response.languages)
        setLanguageNames(response.language_names || {})
      }
    } catch (error) {
      console.error('Failed to load languages:', error)
    }
  }

  const startTranslation = async () => {
    if (!count || !sourceLang || !targetLang) {
      showToast('Please fill in all required fields', 'warning')
      return
    }

    if (parseInt(count) < 1 || parseInt(count) > 1000) {
      showToast('Count must be between 1 and 1000', 'warning')
      return
    }

    if (sourceLang === targetLang) {
      showToast('Source and target languages must be different', 'warning')
      return
    }

    try {
      setLoading(true)
      showLoading('Starting translation...')
      
      const response = await apiClient.translateProducts(parseInt(count), targetLang, sourceLang)
      
      setTaskId(response.task_id)
      setTaskStatus({
        status: 'queued',
        progress: 0,
        message: response.message,
        details: { completed: 0, failed: 0 }
      })
      
      const interval = setInterval(async () => {
        try {
          const status = await apiClient.getTranslationStatus(response.task_id)
          setTaskStatus(status)
          
          if (status.status === 'completed' || status.status === 'failed') {
            clearInterval(interval)
            setProgressInterval(null)
            if (status.status === 'completed') {
              // Clear cache to ensure fresh translated data on next load
              apiClient.clearCache()
              showToast('Translation completed successfully', 'success')
            } else {
              showToast('Translation failed', 'error')
            }
          }
        } catch (error) {
          console.error('Failed to get translation status:', error)
          if (error.message?.includes('404')) {
            clearInterval(interval)
            setProgressInterval(null)
            showToast('Translation task was completed while you were away', 'info')
          }
        }
      }, 2000)
      
      setProgressInterval(interval)
      showToast(response.message, 'success')
    } catch (error) {
      console.error('Failed to start translation:', error)
      showToast(error.message || 'Failed to start translation', 'error')
    } finally {
      setLoading(false)
      hideLoading()
    }
  }

  const handleClose = () => {
    if (progressInterval) {
      clearInterval(progressInterval)
      setProgressInterval(null)
    }
    setTaskId(null)
    setTaskStatus(null)
    onHide()
  }

  const getStatusBadgeClass = (status) => {
    const classes = {
      'queued': 'bg-info',
      'running': 'bg-warning',
      'completed': 'bg-success',
      'failed': 'bg-danger',
    }
    return classes[status] || 'bg-secondary'
  }

  return (
    <Modal show={show} onHide={handleClose} size="lg">
      <Modal.Header closeButton>
        <Modal.Title>
          <i className="bi bi-translate"></i> Translate Products
        </Modal.Title>
      </Modal.Header>
      <Modal.Body>
        {taskId && taskStatus ? (
          <div>
            <Alert variant="info">
              <div className="d-flex justify-content-between align-items-center mb-2">
                <strong>Task ID:</strong>
                <span>{taskId}</span>
              </div>
              <div className="d-flex justify-content-between align-items-center mb-2">
                <strong>Status:</strong>
                <span className={`badge ${getStatusBadgeClass(taskStatus.status)}`}>
                  {taskStatus.status}
                </span>
              </div>
            </Alert>
            
            <div className="mb-3">
              <div className="d-flex justify-content-between mb-1">
                <span>Progress</span>
                <span>{taskStatus.progress || 0}%</span>
              </div>
              <ProgressBar now={taskStatus.progress || 0} />
            </div>

            <div className="mb-3">
              <div className="d-flex justify-content-between">
                <span>Completed:</span>
                <strong>{taskStatus.details?.completed || 0}</strong>
              </div>
              <div className="d-flex justify-content-between">
                <span>Failed:</span>
                <strong>{taskStatus.details?.failed || 0}</strong>
              </div>
            </div>

            {taskStatus.message && (
              <Alert variant="info">
                <small>{taskStatus.message}</small>
              </Alert>
            )}

            {(taskStatus.status === 'completed' || taskStatus.status === 'failed') && (
              <Button variant="primary" onClick={handleClose} className="w-100">
                Close
              </Button>
            )}
          </div>
        ) : (
          <Form>
            <Form.Group className="mb-3">
              <Form.Label>Number of Products to Translate</Form.Label>
              <Form.Control
                type="number"
                min="1"
                max="1000"
                value={count}
                onChange={(e) => setCount(e.target.value)}
                required
              />
              <Form.Text className="text-muted">
                Enter the number of products to translate (1-1000)
              </Form.Text>
            </Form.Group>

            <Form.Group className="mb-3">
              <Form.Label>Source Language</Form.Label>
              <Form.Select
                value={sourceLang}
                onChange={(e) => setSourceLang(e.target.value)}
                required
              >
                <option value="">Select source language...</option>
                {languages.map(lang => (
                  <option key={lang} value={lang}>
                    {languageNames[lang] || lang}
                  </option>
                ))}
              </Form.Select>
            </Form.Group>

            <Form.Group className="mb-3">
              <Form.Label>Target Language</Form.Label>
              <Form.Select
                value={targetLang}
                onChange={(e) => setTargetLang(e.target.value)}
                required
              >
                <option value="">Select target language...</option>
                {languages.map(lang => (
                  <option key={lang} value={lang}>
                    {languageNames[lang] || lang}
                  </option>
                ))}
              </Form.Select>
            </Form.Group>

            <Button
              variant="primary"
              onClick={startTranslation}
              disabled={loading}
              className="w-100"
            >
              {loading ? 'Starting Translation...' : 'Start Translation'}
            </Button>
          </Form>
        )}
      </Modal.Body>
      {!taskId && (
        <Modal.Footer>
          <Button variant="secondary" onClick={handleClose}>
            Close
          </Button>
        </Modal.Footer>
      )}
    </Modal>
  )
}

export default TranslationModal

