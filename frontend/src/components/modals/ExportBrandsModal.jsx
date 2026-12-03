import React, { useState, useEffect } from 'react'
import { Modal, Button, Form, Spinner } from 'react-bootstrap'
import XLSXStyle from 'xlsx-js-style'
import { useApp } from '../../contexts/AppContext'
import apiClient from '../../services/api'

/** Excel (.xlsx) cell text limit (inclusive). Longer values throw from the writer. */
const EXCEL_MAX_CELL_CHARS = 32767

function truncate(value) {
  const s = value === null || value === undefined ? '' : String(value)
  if (s.length <= EXCEL_MAX_CELL_CHARS) return s
  const suffix = '… (truncated)'
  return s.slice(0, EXCEL_MAX_CELL_CHARS - suffix.length) + suffix
}

function ExportBrandsModal({ show, onHide }) {
  const { showToast } = useApp()
  const [exportFormat, setExportFormat] = useState('excel')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (show) setExportFormat('excel')
  }, [show])

  const prepareRows = (items) =>
    items.map((item) => {
      const eu = item.eu_responsible || {}
      const addr = eu.address || {}
      return {
        id: item.id || '',
        name: item.name || '',
        description: item.description || '',
        is_verified: item.is_verified ? 'Yes' : 'No',
        logo_url: item.logo_url || '',
        images: Array.isArray(item.images) ? item.images.join(', ') : '',
        eu_company_name: eu.company_name || '',
        eu_mobile: eu.mobile || '',
        eu_email: eu.email || '',
        eu_address_line_1: addr.address_line_1 || '',
        eu_address_line_2: addr.address_line_2 || '',
        eu_country_region: addr.country_region || '',
        eu_zip_code: addr.zip_code || '',
        eu_state_city_town: addr.state_city_town || '',
        created_at: item.created_at ? new Date(item.created_at).toISOString() : '',
        updated_at: item.updated_at ? new Date(item.updated_at).toISOString() : '',
      }
    })

  const exportToExcel = (rows, filename) => {
    const safeRows = rows.map((row) => {
      const out = {}
      for (const key of Object.keys(row)) out[key] = truncate(row[key])
      return out
    })

    const worksheet = XLSXStyle.utils.json_to_sheet(safeRows)

    if (safeRows.length > 0) {
      worksheet['!cols'] = Object.keys(safeRows[0]).map((key) => ({
        wch: Math.min(
          60,
          Math.max(key.length, ...safeRows.map((r) => String(r[key] || '').length).slice(0, 100)) + 2
        ),
      }))
    }

    const range = XLSXStyle.utils.decode_range(worksheet['!ref'] || 'A1')
    for (let R = range.s.r; R <= range.e.r; R++) {
      for (let C = range.s.c; C <= range.e.c; C++) {
        const addr = XLSXStyle.utils.encode_cell({ r: R, c: C })
        if (!worksheet[addr]) continue
        worksheet[addr].s = { alignment: { wrapText: true, vertical: 'center', horizontal: 'center' } }
      }
    }

    const workbook = XLSXStyle.utils.book_new()
    XLSXStyle.utils.book_append_sheet(workbook, worksheet, 'Brands')
    XLSXStyle.writeFile(workbook, filename)
  }

  const exportToJson = (rows, filename) => {
    const blob = new Blob([JSON.stringify(rows, null, 2)], { type: 'application/json' })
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
      const response = await apiClient.getBrandExportData()
      const items = response?.items ?? []

      if (items.length === 0) {
        showToast('No brands to export', 'warning')
        return
      }

      const rows = prepareRows(items)
      const timestamp = new Date().toISOString().split('T')[0]
      const filename = `brands_export_${timestamp}`

      if (exportFormat === 'excel') {
        exportToExcel(rows, `${filename}.xlsx`)
        showToast(`Successfully exported ${items.length} brands to Excel`, 'success')
      } else {
        exportToJson(rows, `${filename}.json`)
        showToast(`Successfully exported ${items.length} brands to JSON`, 'success')
      }

      onHide()
    } catch (error) {
      console.error('Export failed:', error)
      showToast(error.message || 'Failed to export brands', 'error')
    } finally {
      setLoading(false)
    }
  }

  return (
    <Modal show={show} onHide={onHide} size="lg">
      <Modal.Header closeButton>
        <Modal.Title>
          <i className="bi bi-download me-2"></i>
          Export Brands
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
              id="brands-format-excel"
              name="brandsExportFormat"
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
              id="brands-format-json"
              name="brandsExportFormat"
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
        <div className="text-muted small">
          <i className="bi bi-info-circle me-1"></i>
          Exports all brand fields including EU responsible company name, address, mobile, and email.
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

export default ExportBrandsModal
