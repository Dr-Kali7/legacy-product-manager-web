import React, { useMemo, useRef } from 'react'
import { Form, Button, InputGroup } from 'react-bootstrap'
import { useApp } from '../../contexts/AppContext'
import apiClient from '../../services/api'
import { getMetafieldAuxiliaryFieldSpec } from '../../utils/metafieldTypes'

function appendGidToListJson(current, gid) {
  const raw = String(current || '').trim()
  try {
    const arr = raw ? JSON.parse(raw) : []
    const next = Array.isArray(arr) ? [...arr, gid] : [gid]
    return JSON.stringify(next)
  } catch {
    return JSON.stringify([gid])
  }
}

function CategoryMetafieldAuxiliaryFields({ shopifyType, isChoiceList, value, onChange, language }) {
  const spec = useMemo(
    () => getMetafieldAuxiliaryFieldSpec(shopifyType, { isChoiceList }),
    [shopifyType, isChoiceList]
  )
  const { showToast, showLoading, hideLoading } = useApp()
  const fileInputRef = useRef(null)
  const listFileInputRef = useRef(null)

  const runUpload = async (file, { forList }) => {
    if (!file || !file.type.startsWith('image/')) {
      showToast('Choose an image file', 'warning')
      return
    }
    showLoading('Uploading to Shopify…')
    try {
      const dataUrl = await new Promise((resolve, reject) => {
        const reader = new FileReader()
        reader.onload = () => resolve(reader.result)
        reader.onerror = () => reject(new Error('Failed to read file'))
        reader.readAsDataURL(file)
      })
      const res = await apiClient.uploadShopifyMetafieldFile({
        image: dataUrl,
        filename: file.name,
        lang: language || undefined,
      })
      const gid = res?.gid
      if (!gid) {
        throw new Error('No GID returned from Shopify')
      }
      if (forList) {
        onChange(appendGidToListJson(value, gid))
      } else {
        onChange(gid)
      }
      showToast(forList ? 'Image added to list.' : 'Image uploaded.', 'success')
    } catch (err) {
      showToast(err.message || 'Upload failed', 'error')
    } finally {
      hideLoading()
    }
  }

  const helper = spec.helper ? (
    <Form.Text className="text-muted d-block mt-1">{spec.helper}</Form.Text>
  ) : null

  if (spec.kind === 'none') {
    return (
      <>
        <Form.Label>Value</Form.Label>
        <div className="small text-muted border rounded px-2 py-2">—</div>
        {helper}
      </>
    )
  }

  const commonText = (extra = {}) => (
    <>
      <Form.Label>{spec.label}</Form.Label>
      <Form.Control
        type="text"
        size="sm"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={spec.placeholder || ''}
        {...extra}
      />
      {helper}
    </>
  )

  switch (spec.kind) {
    case 'choice_options':
      return (
        <>
          <Form.Label>{spec.label}</Form.Label>
          <Form.Control
            type="text"
            size="sm"
            value={value}
            onChange={(e) => onChange(e.target.value)}
            placeholder={spec.placeholder}
          />
          {helper}
        </>
      )
    case 'default_text':
      return commonText()
    case 'default_textarea':
      return (
        <>
          <Form.Label>{spec.label}</Form.Label>
          <Form.Control
            as="textarea"
            rows={spec.rows || 3}
            size="sm"
            value={value}
            onChange={(e) => onChange(e.target.value)}
            placeholder={spec.placeholder || ''}
            spellCheck={false}
          />
          {helper}
        </>
      )
    case 'json_value':
    case 'list_json': {
      const uploadOnlyList = spec.showListImageUpload && spec.listFileUploadOnly
      return (
        <>
          <Form.Label>{spec.label}</Form.Label>
          <div className="d-flex flex-wrap gap-2 align-items-start mb-1">
            {spec.showListImageUpload && (
              <>
                <input
                  ref={listFileInputRef}
                  type="file"
                  accept="image/*"
                  className="d-none"
                  onChange={(e) => {
                    const f = e.target.files?.[0]
                    if (f) {
                      runUpload(f, { forList: true })
                    }
                    e.target.value = ''
                  }}
                />
                <Button
                  type="button"
                  variant="outline-secondary"
                  size="sm"
                  onClick={() => listFileInputRef.current?.click()}
                >
                  <i className="bi bi-upload me-1" />
                  Upload image
                </Button>
              </>
            )}
          </div>
          {!uploadOnlyList && (
            <>
              <Form.Control
                as="textarea"
                rows={spec.rows || 5}
                size="sm"
                value={value}
                onChange={(e) => onChange(e.target.value)}
                placeholder={spec.placeholder || ''}
                spellCheck={false}
                className="font-monospace small"
              />
              {helper}
            </>
          )}
        </>
      )
    }
    case 'boolean_select':
      return (
        <>
          <Form.Label>{spec.label}</Form.Label>
          <Form.Select
            size="sm"
            value={value}
            onChange={(e) => onChange(e.target.value)}
          >
            <option value="">No default</option>
            <option value="true">True</option>
            <option value="false">False</option>
          </Form.Select>
          {helper}
        </>
      )
    case 'integer':
      return (
        <>
          <Form.Label>{spec.label}</Form.Label>
          <Form.Control
            type="number"
            step={1}
            size="sm"
            value={value}
            onChange={(e) => onChange(e.target.value)}
            placeholder={spec.placeholder}
          />
          {helper}
        </>
      )
    case 'decimal':
      return (
        <>
          <Form.Label>{spec.label}</Form.Label>
          <Form.Control
            type="number"
            step="any"
            size="sm"
            value={value}
            onChange={(e) => onChange(e.target.value)}
            placeholder={spec.placeholder}
          />
          {helper}
        </>
      )
    case 'date':
      return (
        <>
          <Form.Label>{spec.label}</Form.Label>
          <Form.Control
            type="date"
            size="sm"
            value={value}
            onChange={(e) => onChange(e.target.value)}
          />
          {helper}
        </>
      )
    case 'datetime':
      return (
        <>
          <Form.Label>{spec.label}</Form.Label>
          <Form.Control
            type="text"
            size="sm"
            value={value}
            onChange={(e) => onChange(e.target.value)}
            placeholder={spec.placeholder}
          />
          {helper}
        </>
      )
    case 'color': {
      const picker = /^#([0-9a-fA-F]{6})$/.test(String(value || '')) ? value : '#000000'
      return (
        <>
          <Form.Label>{spec.label}</Form.Label>
          <InputGroup size="sm">
            <Form.Control
              type="color"
              value={picker}
              onChange={(e) => onChange(e.target.value.toUpperCase())}
              title="Pick color"
              style={{ maxWidth: '48px' }}
            />
            <Form.Control
              type="text"
              value={value}
              onChange={(e) => onChange(e.target.value)}
              placeholder="#RRGGBB"
            />
          </InputGroup>
          {helper}
        </>
      )
    }
    case 'url':
      return (
        <>
          <Form.Label>{spec.label}</Form.Label>
          <Form.Control
            type="url"
            size="sm"
            value={value}
            onChange={(e) => onChange(e.target.value)}
            placeholder={spec.placeholder}
          />
          {helper}
        </>
      )
    case 'id_text':
      return (
        <>
          <Form.Label>{spec.label}</Form.Label>
          <Form.Control
            type="text"
            size="sm"
            maxLength={255}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            placeholder={spec.placeholder}
          />
          {helper}
        </>
      )
    case 'reference_gid':
      return (
        <>
          <Form.Label>{spec.label}</Form.Label>
          <Form.Control
            type="text"
            size="sm"
            value={value}
            onChange={(e) => onChange(e.target.value)}
            placeholder={spec.placeholder}
            spellCheck={false}
            className="font-monospace small"
          />
          {helper}
        </>
      )
    case 'file_reference':
      return (
        <>
          <Form.Label>{spec.label}</Form.Label>
          <input
            ref={fileInputRef}
            type="file"
            accept="image/*"
            className="d-none"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) {
                runUpload(f, { forList: false })
              }
              e.target.value = ''
            }}
          />
          <div className="d-flex flex-wrap gap-2">
            <Button
              type="button"
              variant="outline-secondary"
              size="sm"
              onClick={() => fileInputRef.current?.click()}
            >
              <i className="bi bi-image me-1" />
              Upload image
            </Button>
          </div>
        </>
      )
    default:
      return (
        <>
          <Form.Label>{spec.label}</Form.Label>
          <Form.Control
            as="textarea"
            rows={spec.rows || 3}
            size="sm"
            value={value}
            onChange={(e) => onChange(e.target.value)}
          />
          {helper}
        </>
      )
  }
}

export default CategoryMetafieldAuxiliaryFields
