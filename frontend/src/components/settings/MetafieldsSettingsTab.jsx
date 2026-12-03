import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { Button, Form, Modal, Table, Alert, Badge, Pagination } from 'react-bootstrap'
import apiClient from '../../services/api'
import { useApp } from '../../contexts/AppContext'
import { useAuth } from '../../contexts/AuthContext'
import ShopifyMetafieldTypePicker from './ShopifyMetafieldTypePicker'
import CategoryMetafieldAuxiliaryFields from './CategoryMetafieldAuxiliaryFields'
import {
  DEFAULT_METAFIELD_PICK,
  buildMetafieldDefinitionFromAuxiliary,
  normalizeCategoryMetafieldIds,
  pickRequiresChoiceOptions,
  resolveMetafieldPickToApiType,
  validateMetafieldAuxiliaryInput,
} from '../../utils/metafieldTypes'

const flattenCategoryTree = (roots, acc = []) => {
  for (const node of roots || []) {
    acc.push(node)
    flattenCategoryTree(node.children || [], acc)
  }
  return acc
}

// Google taxonomy can hold thousands of categories. content-visibility skips
// layout/paint for rows scrolled out of view so the modal opens instantly;
// contain-intrinsic-size reserves each row's height for correct scrollbar sizing.
const CATEGORY_ROW_STYLE = { contentVisibility: 'auto', containIntrinsicSize: '0 1.75rem' }

const CategoryBindRow = React.memo(function CategoryBindRow({ category, checked, onToggle }) {
  return (
    <div style={CATEGORY_ROW_STYLE}>
      <Form.Check
        type="checkbox"
        id={`cat-bind-${category.id}`}
        label={`${category.id} — ${category.name}`}
        checked={checked}
        onChange={() => onToggle(category.id)}
      />
    </div>
  )
})

const collectCategoryIdsBoundToMetafield = (roots, metafieldId) => {
  const ids = []
  const walk = (nodes) => {
    for (const n of nodes || []) {
      if (normalizeCategoryMetafieldIds(n.metafields).includes(metafieldId)) {
        ids.push(n.id)
      }
      walk(n.children || [])
    }
  }
  walk(roots)
  return ids
}

function MetafieldsSettingsTab({ isActive, onRegistryUpdated }) {
  const { showToast } = useApp()
  const { hasPermission } = useAuth()
  const canCreate = hasPermission('super_admin') || hasPermission('editor')
  const canEdit = hasPermission('super_admin') || hasPermission('contributor') || hasPermission('editor')
  const canDelete = hasPermission('super_admin')

  const [rows, setRows] = useState([])
  const [channels, setChannels] = useState([])
  const [categoryTree, setCategoryTree] = useState([])
  const [loading, setLoading] = useState(false)
  const [showModal, setShowModal] = useState(false)
  const [editing, setEditing] = useState(null)
  const [formError, setFormError] = useState('')

  const [name, setName] = useState('')
  const [metafieldPick, setMetafieldPick] = useState(DEFAULT_METAFIELD_PICK)
  const [metafieldAuxValue, setMetafieldAuxValue] = useState('')
  const [channelIds, setChannelIds] = useState(() => new Set())
  const [categoriesToBind, setCategoriesToBind] = useState(() => new Set())
  const [categoryBindSearch, setCategoryBindSearch] = useState('')
  const [categoryBindQuery, setCategoryBindQuery] = useState('')
  const [submitting, setSubmitting] = useState(false)

  // Search + pagination state (client-side, same pattern as Brands.jsx)
  const [searchTerm, setSearchTerm] = useState('')
  const [currentPage, setCurrentPage] = useState(1)
  const itemsPerPage = 10

  // Debounce the search so filtering/re-rendering the full category list
  // doesn't run on every keystroke.
  useEffect(() => {
    const t = setTimeout(() => setCategoryBindQuery(categoryBindSearch), 200)
    return () => clearTimeout(t)
  }, [categoryBindSearch])

  const flatCategories = useMemo(() => flattenCategoryTree(categoryTree), [categoryTree])

  const filteredCategoriesForBind = useMemo(() => {
    const q = categoryBindQuery.trim().toLowerCase()
    if (!q) return flatCategories
    return flatCategories.filter(
      (c) =>
        String(c.id || '')
          .toLowerCase()
          .includes(q) || String(c.name || '')
          .toLowerCase()
          .includes(q)
    )
  }, [flatCategories, categoryBindQuery])

  const filteredRows = useMemo(() => {
    const q = searchTerm.trim().toLowerCase()
    if (!q) return rows
    return rows.filter((m) => {
      const nameMatch = String(m.name || '').toLowerCase().includes(q)
      const typeMatch = String(m.shopify_type || '').toLowerCase().includes(q)
      const channelMatch = (m.channel_ids || []).some((cid) => {
        const ch = channels.find((c) => c.id === cid)
        return String(ch?.name || cid || '').toLowerCase().includes(q)
      })
      return nameMatch || typeMatch || channelMatch
    })
  }, [rows, channels, searchTerm])

  useEffect(() => {
    setCurrentPage(1)
  }, [searchTerm])

  const totalPages = Math.ceil(filteredRows.length / itemsPerPage)
  const startIndex = (currentPage - 1) * itemsPerPage
  const paginatedRows = filteredRows.slice(startIndex, startIndex + itemsPerPage)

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

  const loadAll = useCallback(async () => {
    try {
      setLoading(true)
      const [mfRes, chRes, catRes] = await Promise.all([
        apiClient.getMetafields(),
        apiClient.getChannels(),
        apiClient.getCategoryManagementCategories(),
      ])
      setRows(mfRes.metafields || [])
      setChannels(chRes.channels || [])
      setCategoryTree(catRes.categories || [])
    } catch (e) {
      console.error(e)
      showToast(e.message || 'Failed to load metafields', 'error')
    } finally {
      setLoading(false)
    }
  }, [showToast])

  useEffect(() => {
    if (isActive) {
      loadAll()
    }
  }, [isActive, loadAll])

  const openCreate = () => {
    setEditing(null)
    setName('')
    setMetafieldPick(DEFAULT_METAFIELD_PICK)
    setMetafieldAuxValue('')
    setChannelIds(new Set())
    setCategoriesToBind(new Set())
    setCategoryBindSearch('')
    setCategoryBindQuery('')
    setFormError('')
    setShowModal(true)
  }

  const openEdit = (row) => {
    const shopifyType = row.shopify_type || 'multi_line_text_field'
    const hasChoices = Array.isArray(row.value_options) && row.value_options.length > 0
    setEditing(row)
    setName(row.name || '')
    setMetafieldPick({
      mode: 'one',
      pickId: hasChoices ? 'one-rec-choice' : 'one-rec-multi',
    })
    setMetafieldAuxValue(
      hasChoices ? row.value_options.join(', ') : row.default_value != null ? String(row.default_value) : ''
    )
    setChannelIds(new Set((row.channel_ids || []).map(String)))
    const bound = collectCategoryIdsBoundToMetafield(categoryTree, row.id)
    setCategoriesToBind(new Set(bound))
    setCategoryBindSearch('')
    setCategoryBindQuery('')
    setFormError('')
    setShowModal(true)
  }

  const selectAllFilteredCategories = () => {
    setCategoriesToBind((prev) => {
      const next = new Set(prev)
      filteredCategoriesForBind.forEach((c) => next.add(c.id))
      return next
    })
  }

  const deselectAllFilteredCategories = () => {
    setCategoriesToBind((prev) => {
      const next = new Set(prev)
      filteredCategoriesForBind.forEach((c) => next.delete(c.id))
      return next
    })
  }

  const toggleChannel = (id) => {
    setChannelIds((prev) => {
      const next = new Set(prev)
      const s = String(id)
      if (next.has(s)) {
        next.delete(s)
      } else {
        next.add(s)
      }
      return next
    })
  }

  const toggleCategoryBind = useCallback((id) => {
    setCategoriesToBind((prev) => {
      const next = new Set(prev)
      if (next.has(id)) {
        next.delete(id)
      } else {
        next.add(id)
      }
      return next
    })
  }, [])

  const handleSubmit = async (e) => {
    e.preventDefault()
    setFormError('')
    const shopifyType = resolveMetafieldPickToApiType(metafieldPick)
    const isChoice = pickRequiresChoiceOptions(metafieldPick)
    const auxError = validateMetafieldAuxiliaryInput(shopifyType, isChoice, metafieldAuxValue ?? '')
    if (auxError) {
      setFormError(auxError)
      return
    }
    const built = buildMetafieldDefinitionFromAuxiliary(shopifyType, isChoice, metafieldAuxValue ?? '')
    const payload = {
      name: name.trim(),
      value_type:
        shopifyType === 'single_line_text_field' && built.value_options.length > 0 ? 'text_option' : 'normal_text',
      shopify_type: shopifyType,
      default_value: built.default_value,
      value_options: built.value_options,
      source: 'pim',
      channel_ids: Array.from(channelIds),
      categories_to_bind: Array.from(categoriesToBind),
    }

    if (!payload.name) {
      setFormError('Enter a display name.')
      return
    }

    try {
      setSubmitting(true)
      if (editing) {
        await apiClient.updateMetafield(editing.id, payload)
        showToast('Metafield updated', 'success')
      } else {
        await apiClient.createMetafield(payload)
        showToast('Metafield created; Shopify EAV metaobject definition was ensured for new channels', 'success')
      }
      apiClient.clearCache()
      setShowModal(false)
      await loadAll()
      onRegistryUpdated?.()
    } catch (err) {
      console.error(err)
      setFormError(err.message || 'Save failed')
    } finally {
      setSubmitting(false)
    }
  }

  const handleDelete = async (row) => {
    if (!window.confirm(`Delete metafield "${row.name || row.id}"? This removes it from all categories.`)) {
      return
    }
    try {
      await apiClient.deleteMetafield(row.id)
      apiClient.clearCache()
      showToast('Metafield deleted', 'success')
      await loadAll()
      onRegistryUpdated?.()
    } catch (err) {
      showToast(err.message || 'Delete failed', 'error')
    }
  }

  return (
    <div className="py-2">
      <div className="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-3">
        <div>
          <h5 className="mb-1">Global metafield definitions</h5>
          <p className="text-muted small mb-0">
            Definitions are stored in the PIM and linked to sales channels. Shopify stores get the EAV{' '}
            <strong>metaobject</strong> type (e.g. product_attribute) when you attach a Shopify channel — not a new
            product metafield definition per attribute.
          </p>
        </div>
        {canCreate ? (
          <Button variant="primary" onClick={openCreate} disabled={loading}>
            <i className="bi bi-plus-lg me-1"></i>
            New metafield
          </Button>
        ) : null}
      </div>

      <div className="mb-3" style={{ maxWidth: '320px' }}>
        <Form.Group>
          <Form.Label className="small text-muted">Search</Form.Label>
          <Form.Control
            type="search"
            placeholder="Search by name, type, or channel…"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </Form.Group>
      </div>

      {loading ? (
        <div className="text-center py-4 text-muted">Loading…</div>
      ) : (
        <Table responsive hover size="sm" className="align-middle">
          <thead>
            <tr>
              <th>Name</th>
              <th>Type</th>
              <th>Channels</th>
              <th style={{ width: '1%' }}></th>
            </tr>
          </thead>
          <tbody>
            {filteredRows.length === 0 ? (
              <tr>
                <td colSpan={4} className="text-muted text-center py-4">
                  {rows.length === 0 ? 'No metafields yet.' : 'No metafields match your search.'}
                </td>
              </tr>
            ) : (
              paginatedRows.map((m) => (
                <tr
                  key={m.id}
                  role={canEdit ? 'button' : undefined}
                  className={canEdit ? 'cursor-pointer' : undefined}
                  onClick={() => {
                    if (canEdit) openEdit(m)
                  }}
                >
                  <td>
                    <div className="fw-medium">{m.name || '—'}</div>
                    <code className="small text-muted">{m.id}</code>
                  </td>
                  <td>{m.shopify_type}</td>
                  <td>
                    {(m.channel_ids || []).length === 0 ? (
                      <span className="text-muted">—</span>
                    ) : (
                      (m.channel_ids || []).map((cid) => {
                        const ch = channels.find((c) => c.id === cid)
                        return (
                          <Badge key={cid} bg="secondary" className="me-1 fw-normal">
                            {ch?.name || cid}
                          </Badge>
                        )
                      })
                    )}
                  </td>
                  <td className="text-nowrap text-end">
                    {canEdit ? (
                      <Button
                        variant="outline-primary"
                        size="sm"
                        className="me-1"
                        onClick={(e) => {
                          e.stopPropagation()
                          openEdit(m)
                        }}
                      >
                        Edit
                      </Button>
                    ) : null}
                    {canDelete ? (
                      <Button
                        variant="outline-danger"
                        size="sm"
                        onClick={(e) => {
                          e.stopPropagation()
                          handleDelete(m)
                        }}
                      >
                        Delete
                      </Button>
                    ) : null}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </Table>
      )}

      {!loading && filteredRows.length > itemsPerPage && (
        <div className="d-flex justify-content-between align-items-center mt-3 pt-3 border-top">
          <small className="text-muted">
            Showing {startIndex + 1}-{Math.min(startIndex + itemsPerPage, filteredRows.length)} of{' '}
            {filteredRows.length} metafields
          </small>
          <Pagination className="mb-0">
            <Pagination.First onClick={() => setCurrentPage(1)} disabled={currentPage === 1} />
            <Pagination.Prev
              onClick={() => setCurrentPage((prev) => Math.max(1, prev - 1))}
              disabled={currentPage === 1}
            />
            {getPageNumbers().map((page) => (
              <Pagination.Item key={page} active={page === currentPage} onClick={() => setCurrentPage(page)}>
                {page}
              </Pagination.Item>
            ))}
            <Pagination.Next
              onClick={() => setCurrentPage((prev) => Math.min(totalPages, prev + 1))}
              disabled={currentPage === totalPages}
            />
            <Pagination.Last onClick={() => setCurrentPage(totalPages)} disabled={currentPage === totalPages} />
          </Pagination>
        </div>
      )}

      <Modal show={showModal} onHide={() => setShowModal(false)} size="lg" backdrop="static">
        <Modal.Header closeButton>
          <Modal.Title>{editing ? 'Edit metafield' : 'Create metafield'}</Modal.Title>
        </Modal.Header>
        <Form onSubmit={handleSubmit}>
          <Modal.Body>
            {formError ? (
              <Alert variant="danger" className="py-2" dismissible onClose={() => setFormError('')}>
                {formError}
              </Alert>
            ) : null}
            <Form.Group className="mb-3">
              <Form.Label>Display name</Form.Label>
              <Form.Control value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Material" />
              <Form.Text className="text-muted">Shown in the PIM and sent to Shopify as the EAV attribute label.</Form.Text>
            </Form.Group>

            <ShopifyMetafieldTypePicker pickState={metafieldPick} onPickChange={setMetafieldPick} />
            <div className="mt-2">
              <CategoryMetafieldAuxiliaryFields
                shopifyType={resolveMetafieldPickToApiType(metafieldPick)}
                isChoiceList={pickRequiresChoiceOptions(metafieldPick)}
                value={metafieldAuxValue}
                onChange={setMetafieldAuxValue}
              />
            </div>

            <div className="mt-3">
              <Form.Label>Channels (Shopify provisioning)</Form.Label>
              <div className="border rounded p-2" style={{ maxHeight: '10rem', overflowY: 'auto' }}>
                {(channels || []).length === 0 ? (
                  <span className="text-muted small">No channels configured.</span>
                ) : (
                  channels.map((ch) => (
                    <Form.Check
                      key={ch.id}
                      type="checkbox"
                      id={`ch-${ch.id}`}
                      label={`${ch.name} (${ch.provider || '—'}${ch.country ? `, ${ch.country}` : ''})`}
                      checked={channelIds.has(String(ch.id))}
                      onChange={() => toggleChannel(ch.id)}
                    />
                  ))
                )}
              </div>
              <Form.Text className="text-muted">
                For each selected <strong>Shopify</strong> channel, the app ensures the EAV metaobject definition exists
                on that store when you save.
              </Form.Text>
            </div>

            <div className="mt-3">
              <Form.Label>Categories (optional)</Form.Label>
              {flatCategories.length > 0 ? (
                <>
                  <Form.Control
                    type="search"
                    size="sm"
                    className="mb-2"
                    placeholder="Search by category id or name…"
                    value={categoryBindSearch}
                    onChange={(e) => setCategoryBindSearch(e.target.value)}
                    autoComplete="off"
                  />
                  <div className="d-flex flex-wrap gap-2 mb-2">
                    <Button type="button" variant="outline-secondary" size="sm" onClick={selectAllFilteredCategories}>
                      Select all{categoryBindQuery.trim() ? ' (filtered)' : ''}
                    </Button>
                    <Button type="button" variant="outline-secondary" size="sm" onClick={deselectAllFilteredCategories}>
                      Deselect all{categoryBindQuery.trim() ? ' (filtered)' : ''}
                    </Button>
                  </div>
                </>
              ) : null}
              <div className="border rounded p-2" style={{ maxHeight: '12rem', overflowY: 'auto' }}>
                {flatCategories.length === 0 ? (
                  <span className="text-muted small">Load categories from the Categories tab first.</span>
                ) : filteredCategoriesForBind.length === 0 ? (
                  <span className="text-muted small">No categories match your search.</span>
                ) : (
                  filteredCategoriesForBind.map((c) => (
                    <CategoryBindRow
                      key={c.id}
                      category={c}
                      checked={categoriesToBind.has(c.id)}
                      onToggle={toggleCategoryBind}
                    />
                  ))
                )}
              </div>
            </div>
          </Modal.Body>
          <Modal.Footer>
            <Button variant="secondary" type="button" onClick={() => setShowModal(false)} disabled={submitting}>
              Cancel
            </Button>
            <Button
              variant="primary"
              type="submit"
              disabled={submitting || (editing ? !canEdit : !canCreate)}
            >
              {submitting ? 'Saving…' : 'Save'}
            </Button>
          </Modal.Footer>
        </Form>
      </Modal>
    </div>
  )
}

export default MetafieldsSettingsTab
