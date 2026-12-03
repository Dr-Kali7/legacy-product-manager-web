import React, { useState, useRef, useEffect } from 'react'
import { Modal, Button, Form, Alert, Row, Col } from 'react-bootstrap'
import { useApp } from '../../contexts/AppContext'
import { useSettings } from '../../contexts/SettingsContext'

const isIOS =
  /iPad|iPhone|iPod/.test(navigator.userAgent) ||
  (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1)

function CameraModal({ show, onHide, onCapture }) {
  const { showToast } = useApp()
  const { settings } = useSettings()
  const [cameraMode, setCameraMode] = useState('local') // 'local' or 'ip'
  const [cameraIP, setCameraIP] = useState('')
  const [stream, setStream] = useState(null)
  const [capturedImages, setCapturedImages] = useState([])
  const videoRef = useRef(null)
  const canvasRef = useRef(null)
  const nativeCaptureRef = useRef(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (show) {
      setCameraMode('local')
      const saved = settings?.general?.cameraIp
      setCameraIP(typeof saved === 'string' ? saved.trim() : '')
      setCapturedImages([])
      setError('')
      stopCamera()
    }
    return () => {
      stopCamera()
    }
  }, [show, settings?.general?.cameraIp])

  useEffect(() => {
    if (stream && videoRef.current && !videoRef.current.srcObject) {
      videoRef.current.srcObject = stream
      videoRef.current.onloadedmetadata = () => {
        videoRef.current?.play().catch(err => {
          console.error('Error playing video:', err)
        })
      }
    }
    return () => {
      if (videoRef.current) {
        videoRef.current.srcObject = null
      }
    }
  }, [stream])

  const stopCamera = () => {
    if (stream) {
      stream.getTracks().forEach(track => track.stop())
      setStream(null)
    }
  }

  const startLocalCamera = async () => {
    try {
      setError('')
      setLoading(true)
      // Try environment first (back camera), fallback to user (front camera)
      let mediaStream = null
      try {
        mediaStream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: 'environment',
            width: { ideal: 99999 },
            height: { ideal: 99999 },
          },
        })
      } catch (envError) {
        mediaStream = await navigator.mediaDevices.getUserMedia({
          video: { width: { ideal: 99999 }, height: { ideal: 99999 } },
        })
      }
      setStream(mediaStream)
    } catch (err) {
      console.error('Error accessing camera:', err)
      setError('Failed to access camera. Please check permissions and try again.')
      showToast('Failed to access camera', 'error')
    } finally {
      setLoading(false)
    }
  }

  const openCameraInNewTab = () => {
    const newWindow = window.open('', '_blank', 'width=800,height=600')
    if (newWindow) {
      newWindow.document.write(`
        <!DOCTYPE html>
        <html>
        <head>
          <title>Camera Capture</title>
          <style>
            body { margin: 0; padding: 20px; font-family: Arial, sans-serif; background: #f5f5f5; }
            .container { max-width: 800px; margin: 0 auto; background: white; padding: 20px; border-radius: 8px; }
            video { width: 100%; max-width: 640px; border: 2px solid #ddd; border-radius: 4px; }
            button { padding: 10px 20px; margin: 10px 5px; font-size: 16px; cursor: pointer; border: none; border-radius: 4px; }
            .capture { background: #28a745; color: white; }
            .close { background: #dc3545; color: white; }
            canvas { display: none; }
            .preview { margin-top: 20px; }
            .preview img { max-width: 100%; border: 2px solid #28a745; border-radius: 4px; }
          </style>
        </head>
        <body>
          <div class="container">
            <h2>Camera Capture</h2>
            <video id="video" autoplay playsinline></video>
            <div>
              <button class="capture" onclick="capturePhoto()">Capture Photo</button>
              <button class="close" onclick="window.close()">Close</button>
            </div>
            <canvas id="canvas"></canvas>
            <div id="preview" class="preview"></div>
          </div>
          <script>
            let stream = null;
            const video = document.getElementById('video');
            const canvas = document.getElementById('canvas');
            const ctx = canvas.getContext('2d');
            
            navigator.mediaDevices.getUserMedia({
                video: { facingMode: 'environment', width: { ideal: 99999 }, height: { ideal: 99999 } }
              })
              .catch(() => navigator.mediaDevices.getUserMedia({
                video: { width: { ideal: 99999 }, height: { ideal: 99999 } }
              }))
              .then(mediaStream => {
                stream = mediaStream;
                video.srcObject = stream;
              })
              .catch(err => {
                alert('Failed to access camera: ' + err.message);
              });
            
            let capturedCount = 0;
            
            function capturePhoto() {
              canvas.width = video.videoWidth;
              canvas.height = video.videoHeight;
              ctx.drawImage(video, 0, 0);
              const imageData = canvas.toDataURL('image/jpeg', 0.95);

              // Send image data back to parent window
              if (window.opener) {
                window.opener.postMessage({ type: 'camera-capture', imageData: imageData }, '*');
              }

              capturedCount++;
              // Show preview
              const preview = document.getElementById('preview');
              const existingPreview = preview.innerHTML;
              preview.innerHTML = existingPreview + '<div style="margin-top: 10px;"><h4>Photo ' + capturedCount + ':</h4><img src="' + imageData + '" alt="Captured photo ' + capturedCount + '" style="max-width: 200px; border: 2px solid #28a745; border-radius: 4px;"></div>';
            }
            
            window.addEventListener('beforeunload', () => {
              if (stream) {
                stream.getTracks().forEach(track => track.stop());
              }
            });
          </script>
        </body>
        </html>
      `)
      newWindow.document.close()
    } else {
      setError('Failed to open new window. Please allow popups for this site.')
      showToast('Failed to open camera window', 'error')
    }
  }

  const connectIPCamera = async () => {
    if (!cameraIP.trim()) {
      setError('Please enter a camera IP address')
      return
    }

    try {
      setError('')
      setLoading(true)
      // Construct MJPEG stream URL (common format for IP cameras)
      const streamUrl = `http://${cameraIP.trim()}/video`
      
      // For IP cameras, we'll create an iframe or image element
      // This is a simplified approach - actual implementation may vary based on camera type
      const ipCameraWindow = window.open('', '_blank', 'width=800,height=600')
      if (ipCameraWindow) {
        ipCameraWindow.document.write(`
          <!DOCTYPE html>
          <html>
          <head>
            <title>IP Camera - ${cameraIP}</title>
            <style>
              body { margin: 0; padding: 20px; font-family: Arial, sans-serif; background: #f5f5f5; }
              .container { max-width: 800px; margin: 0 auto; background: white; padding: 20px; border-radius: 8px; }
              img { width: 100%; max-width: 640px; border: 2px solid #ddd; border-radius: 4px; }
              button { padding: 10px 20px; margin: 10px 5px; font-size: 16px; cursor: pointer; border: none; border-radius: 4px; }
              .capture { background: #28a745; color: white; }
              .close { background: #dc3545; color: white; }
              canvas { display: none; }
              .preview { margin-top: 20px; }
              .preview img { max-width: 100%; border: 2px solid #28a745; border-radius: 4px; }
              .error { color: red; padding: 10px; background: #ffe6e6; border-radius: 4px; }
            </style>
          </head>
          <body>
            <div class="container">
              <h2>IP Camera - ${cameraIP}</h2>
              <div id="error" class="error" style="display: none;"></div>
              <img id="cameraStream" src="http://${cameraIP.trim()}/video" 
                   onerror="handleError()" 
                   crossorigin="anonymous" />
              <div>
                <button class="capture" onclick="capturePhoto()">Capture Photo</button>
                <button class="close" onclick="window.close()">Close</button>
              </div>
              <canvas id="canvas"></canvas>
              <div id="preview" class="preview"></div>
            </div>
            <script>
              const img = document.getElementById('cameraStream');
              const canvas = document.getElementById('canvas');
              const ctx = canvas.getContext('2d');
              const errorDiv = document.getElementById('error');
              
              function handleError() {
                errorDiv.style.display = 'block';
                errorDiv.textContent = 'Failed to connect to camera. Please check the IP address and ensure the camera supports MJPEG streaming at /video endpoint.';
              }
              
              let capturedCount = 0;
              
              function capturePhoto() {
                try {
                  canvas.width = img.naturalWidth || 640;
                  canvas.height = img.naturalHeight || 480;
                  ctx.drawImage(img, 0, 0);
                  const imageData = canvas.toDataURL('image/jpeg', 0.9);
                  
                  // Send image data back to parent window
                  if (window.opener) {
                    window.opener.postMessage({ type: 'camera-capture', imageData: imageData }, '*');
                  }
                  
                  capturedCount++;
                  // Show preview
                  const preview = document.getElementById('preview');
                  const existingPreview = preview.innerHTML;
                  preview.innerHTML = existingPreview + '<div style="margin-top: 10px;"><h4>Photo ' + capturedCount + ':</h4><img src="' + imageData + '" alt="Captured photo ' + capturedCount + '" style="max-width: 200px; border: 2px solid #28a745; border-radius: 4px;"></div>';
                } catch (err) {
                  alert('Failed to capture photo: ' + err.message);
                }
              }
            </script>
          </body>
          </html>
        `)
        ipCameraWindow.document.close()
      } else {
        setError('Failed to open new window. Please allow popups for this site.')
        showToast('Failed to open camera window', 'error')
      }
    } catch (err) {
      console.error('Error connecting to IP camera:', err)
      setError('Failed to connect to IP camera. Please check the IP address.')
      showToast('Failed to connect to IP camera', 'error')
    } finally {
      setLoading(false)
    }
  }

  const captureFromLocalCamera = () => {
    if (!videoRef.current || !canvasRef.current || !stream) return

    const video = videoRef.current
    const canvas = canvasRef.current
    const ctx = canvas.getContext('2d')

    if (video.videoWidth === 0 || video.videoHeight === 0) {
      setError('Camera is not ready. Please wait a moment and try again.')
      return
    }

    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    ctx.drawImage(video, 0, 0)

    const imageData = canvas.toDataURL('image/jpeg', 0.9)
    setCapturedImages(prev => [...prev, imageData])
    showToast('Photo captured! You can capture more or click "Add Photos" to finish.', 'success')
  }

  const removeCapturedImage = (index) => {
    setCapturedImages(prev => prev.filter((_, i) => i !== index))
  }

  const handleConfirm = () => {
    if (capturedImages.length > 0) {
      // Always pass as array (even if single image) for consistency
      onCapture(capturedImages)
      setCapturedImages([])
      onHide()
    }
  }

  // Listen for messages from camera windows (new tab and IP camera)
  useEffect(() => {
    const handleMessage = (event) => {
      if (event.data && event.data.type === 'camera-capture') {
        setCapturedImages(prev => [...prev, event.data.imageData])
        showToast('Photo captured! You can capture more or close the camera window.', 'success')
      }
    }

    if (show) {
      window.addEventListener('message', handleMessage)
    }
    return () => {
      window.removeEventListener('message', handleMessage)
    }
  }, [show, showToast])

  const handleClose = () => {
    stopCamera()
    setCapturedImages([])
    setError('')
    onHide()
  }

  return (
    <Modal show={show} onHide={handleClose} size="lg">
      <Modal.Header closeButton>
        <Modal.Title>
          <i className="bi bi-camera me-2"></i>
          Take Logistics Photo
        </Modal.Title>
      </Modal.Header>
      <Modal.Body>
        {error && (
          <Alert variant="danger" dismissible onClose={() => setError('')}>
            <i className="bi bi-exclamation-triangle me-1"></i> {error}
          </Alert>
        )}

        <Form.Group className="mb-3">
          <Form.Label>Camera Mode</Form.Label>
          <Form.Select
            value={cameraMode}
            onChange={(e) => {
              setCameraMode(e.target.value)
              stopCamera()
              setCapturedImages([])
              setError('')
            }}
          >
            <option value="local">Use Local Camera (In Modal)</option>
            <option value="newtab">Open Camera in New Tab</option>
            <option value="ip">Connect to IP Camera</option>
          </Form.Select>
        </Form.Group>

        {cameraMode === 'local' && (
          <>
            {isIOS ? (
              <div className="mb-3">
                <p className="text-muted small mb-2">
                  <i className="bi bi-info-circle me-1"></i>
                  On iOS the native camera opens directly for full-resolution capture.
                </p>
                <Button
                  variant="primary"
                  onClick={() => nativeCaptureRef.current?.click()}
                >
                  <i className="bi bi-camera me-1"></i>
                  Open Camera
                </Button>
                <input
                  ref={nativeCaptureRef}
                  type="file"
                  accept="image/*"
                  capture="environment"
                  multiple
                  style={{ display: 'none' }}
                  onChange={(e) => {
                    const files = Array.from(e.target.files || [])
                    files.forEach((file) => {
                      const reader = new FileReader()
                      reader.onload = (ev) => {
                        setCapturedImages((prev) => [...prev, ev.target.result])
                        showToast('Photo captured!', 'success')
                      }
                      reader.readAsDataURL(file)
                    })
                    e.target.value = ''
                  }}
                />
              </div>
            ) : (
              <>
                <div className="mb-3">
                  {!stream ? (
                    <Button
                      variant="primary"
                      onClick={startLocalCamera}
                      disabled={loading}
                    >
                      {loading ? (
                        <>
                          <span className="spinner-border spinner-border-sm me-1"></span>
                          Starting...
                        </>
                      ) : (
                        <>
                          <i className="bi bi-camera me-1"></i>
                          Start Camera
                        </>
                      )}
                    </Button>
                  ) : null}
                </div>
                {stream && (
                  <div className="mb-3">
                    <video
                      ref={videoRef}
                      autoPlay
                      playsInline
                      muted
                      style={{
                        width: '100%',
                        maxWidth: '640px',
                        border: '2px solid #ddd',
                        borderRadius: '4px',
                        backgroundColor: '#000'
                      }}
                    />
                    <canvas
                      ref={canvasRef}
                      style={{ display: 'none' }}
                    />
                    <div className="mt-2">
                      <Button
                        variant="success"
                        onClick={captureFromLocalCamera}
                        className="me-2"
                      >
                        <i className="bi bi-camera-fill me-1"></i>
                        Capture Photo
                      </Button>
                      <Button
                        variant="secondary"
                        onClick={stopCamera}
                      >
                        <i className="bi bi-stop me-1"></i>
                        Stop Camera
                      </Button>
                    </div>
                  </div>
                )}
              </>
            )}
          </>
        )}

        {cameraMode === 'newtab' && (
          <div className="mb-3">
            <p className="text-muted">
              Click the button below to open the camera in a new tab. Capture a photo there and it will be added here.
            </p>
            <Button
              variant="primary"
              onClick={openCameraInNewTab}
            >
              <i className="bi bi-box-arrow-up-right me-1"></i>
              Open Camera in New Tab
            </Button>
          </div>
        )}

        {cameraMode === 'ip' && (
          <div className="mb-3">
            <Form.Group className="mb-3">
              <Form.Label>Camera IP Address</Form.Label>
              <Form.Control
                type="text"
                placeholder="192.168.1.100"
                value={cameraIP}
                onChange={(e) => setCameraIP(e.target.value)}
              />
              <Form.Text className="text-muted">
                Enter the IP address of your camera. The camera should support MJPEG streaming at /video endpoint.
              </Form.Text>
            </Form.Group>
            <Button
              variant="primary"
              onClick={connectIPCamera}
              disabled={loading || !cameraIP.trim()}
            >
              {loading ? (
                <>
                  <span className="spinner-border spinner-border-sm me-1"></span>
                  Connecting...
                </>
              ) : (
                <>
                  <i className="bi bi-router me-1"></i>
                  Connect to Camera
                </>
              )}
            </Button>
          </div>
        )}

        {capturedImages.length > 0 && (
          <div className="mt-3">
            <h6>Captured Photos ({capturedImages.length}):</h6>
            <div className="d-flex flex-wrap gap-2 mb-2">
              {capturedImages.map((image, index) => (
                <div key={index} style={{ position: 'relative' }}>
                  <img
                    src={image}
                    alt={`Captured ${index + 1}`}
                    style={{
                      width: '120px',
                      height: '120px',
                      objectFit: 'cover',
                      border: '2px solid #28a745',
                      borderRadius: '4px'
                    }}
                  />
                  <Button
                    variant="danger"
                    size="sm"
                    style={{
                      position: 'absolute',
                      top: '-8px',
                      right: '-8px',
                      borderRadius: '50%',
                      width: '24px',
                      height: '24px',
                      padding: 0,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center'
                    }}
                    onClick={() => removeCapturedImage(index)}
                  >
                    <i className="bi bi-x" style={{ fontSize: '12px' }}></i>
                  </Button>
                </div>
              ))}
            </div>
            <p className="text-muted small mb-0">
              <i className="bi bi-info-circle me-1"></i>
              You can capture more photos or click "Add Photos" to add all {capturedImages.length} photo(s).
            </p>
          </div>
        )}
      </Modal.Body>
      <Modal.Footer>
        <Button variant="secondary" onClick={handleClose}>
          Cancel
        </Button>
        <Button
          variant="primary"
          onClick={handleConfirm}
          disabled={capturedImages.length === 0}
        >
          <i className="bi bi-check me-1"></i>
          Add {capturedImages.length > 0 ? `${capturedImages.length} Photo${capturedImages.length > 1 ? 's' : ''}` : 'Photos'}
        </Button>
      </Modal.Footer>
    </Modal>
  )
}

export default CameraModal

