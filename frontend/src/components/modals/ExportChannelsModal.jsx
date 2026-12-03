import React, { useState, useEffect } from 'react'
import { Modal, Button, Form, Spinner } from 'react-bootstrap'
import { useApp } from '../../contexts/AppContext'
import apiClient from '../../services/api'
import * as XLSX from 'xlsx'

/** Excel (.xlsx) cell text limit (inclusive). Longer values throw from the writer. */
const EXCEL_MAX_CELL_CHARS = 32767

function truncateForExcelCell(value) {
  const s = value === null || value === undefined ? '' : String(value)
  if (s.length <= EXCEL_MAX_CELL_CHARS) return s
  const suffix = '… (truncated)'
  return s.slice(0, EXCEL_MAX_CELL_CHARS - suffix.length) + suffix
}

function ExportChannelsModal({ show, onHide }) {
  const { showToast } = useApp()
  const [exportFormat, setExportFormat] = useState('excel')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (show) {
      setExportFormat('excel')
    }
  }, [show])

  const formatCellValue = (value, key) => {
    if (value === null || value === undefined) return ''

    if (Array.isArray(value)) {
      return value.join(', ')
    }

    if (typeof value === 'object') {
      return JSON.stringify(value)
    }

    if (typeof value === 'boolean') {
      return value ? 'Yes' : 'No'
    }

    if (key === 'created_at' || key === 'updated_at') {
      try {
        return new Date(value).toISOString()
      } catch (e) {
        return String(value)
      }
    }

    return value
  }

  const prepareExportRows = (items) => {
    return items.map((item) => {
      const row = {}
      const keys = [
        'id', 'name', 'description', 'image_url', 'country',
        'authorized_brands', 'commisions', 'created_at', 'updated_at',
        'products_count', 'min_price', 'max_price'
      ]
      keys.forEach((key) => {
        let val = item[key]
        if (key === 'min_price' || key === 'max_price') {
          val = typeof val === 'object' && val !== null && 'price' in val ? val.price : val
        }
        row[key] = formatCellValue(val, key)
      })
      return row
    })
  }

  const exportToExcel = (data, filename) => {
    const safeRows = data.map((row) => {
      const out = {}
      for (const key of Object.keys(row)) {
        out[key] = truncateForExcelCell(row[key])
      }
      return out
    })
    const worksheet = XLSX.utils.json_to_sheet(safeRows)
    const workbook = XLSX.utils.book_new()
    XLSX.utils.book_append_sheet(workbook, worksheet, 'Channels')

    if (safeRows.length > 0) {
      const columnWidths = Object.keys(safeRows[0]).map((key) => ({
        wch: Math.min(
          50,
          Math.max(
            key.length,
            ...safeRows.map((row) => String(row[key] || '').length).slice(0, 100)
          ) + 2
        )
      }))
      worksheet['!cols'] = columnWidths
    }

    XLSX.writeFile(workbook, filename)
  }

  const exportToJson = (data, filename) => {
    const jsonString = JSON.stringify(data, null, 2)
    const blob = new Blob([jsonString], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
  }

  const handleExport = async () => {
    setLoading(true)
    try {
      const response = await apiClient.getChannelExportData()
      const items = response?.items ?? []

      if (items.length === 0) {
        showToast('No channels to export', 'warning')
        return
      }

      const exportData = prepareExportRows(items)
      const timestamp = new Date().toISOString().split('T')[0]
      const filename = `channels_export_${timestamp}`

      if (exportFormat === 'excel') {
        exportToExcel(exportData, `${filename}.xlsx`)
        showToast(`Successfully exported ${items.length} channels to Excel`, 'success')
      } else {
        exportToJson(exportData, `${filename}.json`)
        showToast(`Successfully exported ${items.length} channels to JSON`, 'success')
      }

      onHide()
    } catch (error) {
      console.error('Export failed:', error)
      showToast(error.message || 'Failed to export channels', 'error')
    } finally {
      setLoading(false)
    }
  }

  return (
    <Modal show={show} onHide={onHide} size="lg">
      <Modal.Header closeButton>
        <Modal.Title>
          <i className="bi bi-download me-2"></i>
          Export Channels
        </Modal.Title>
      </Modal.Header>
      <Modal.Body>
        <div className="mb-3">
          <h6 className="mb-3">
            <i className="bi bi-file-earmark me-2"></i>
            Export Format
          </h6>
          <div className="d-flex gap-4">
            <Form.Check
              type="radio"
              id="channels-format-excel"
              name="channelsExportFormat"
              label={
                <span>
                  <i className="bi bi-file-earmark-excel text-success me-1"></i>
                  Excel (.xlsx)
                </span>
              }
              checked={exportFormat === 'excel'}
              onChange={() => setExportFormat('excel')}
            />
            <Form.Check
              type="radio"
              id="channels-format-json"
              name="channelsExportFormat"
              label={
                <span>
                  <i className="bi bi-filetype-json text-warning me-1"></i>
                  JSON (.json)
                </span>
              }
              checked={exportFormat === 'json'}
              onChange={() => setExportFormat('json')}
            />
          </div>
        </div>
      </Modal.Body>
      <Modal.Footer>
        <Button variant="secondary" onClick={onHide} disabled={loading}>
          Cancel
        </Button>
        <Button variant="primary" onClick={handleExport} disabled={loading}>
          {loading ? (
            <>
              <Spinner animation="border" size="sm" className="me-2" />
              Exporting...
            </>
          ) : (
            <>
              <i className="bi bi-download me-2"></i>
              Export {exportFormat === 'excel' ? 'to Excel' : 'to JSON'}
            </>
          )}
        </Button>
      </Modal.Footer>
    </Modal>
  )
}

export default ExportChannelsModal
