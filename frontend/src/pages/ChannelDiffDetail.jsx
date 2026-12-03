import React, { useEffect, useState, useCallback, useMemo } from 'react'
import { Container, Row, Col, Button, Spinner, Table, Form, Badge, Pagination } from 'react-bootstrap'
import { Link, useParams } from 'react-router-dom'
import apiClient from '../services/api'
import { useApp } from '../contexts/AppContext'
import { formatCurrency } from '../utils/helpers'

/** Single fetch size (server max); table uses client-side pages + search only. */
const FETCH_LIMIT = 50_000

const getImageUrl = (img) => (typeof img === 'string' ? img : img?.url)

function getPrimaryProductImageUrl(product) {
  if (product.ecommerce_images?.length > 0) {
    return getImageUrl(product.ecommerce_images[0])
  }
  return product.picture_url || (product.real_img_link && product.real_img_link[0])
}

function getDisplayPrice(product, channelName) {
  if (channelName && product.channels && typeof product.channels === 'object') {
    const ch = product.channels[channelName]
    if (ch && typeof ch === 'object') {
      const mp = ch.min_price
      if (mp != null && String(mp).trim() !== '') {
        const n = Number(mp)
        if (!Number.isNaN(n)) return formatCurrency(n)
      }
    }
  }
  const pa = product?.pa
  if (pa != null && String(pa).trim() !== '') {
    const n = Number(pa)
    if (!Number.isNaN(n)) return formatCurrency(n)
  }
  const raw = product?.price
  if (raw != null && raw !== '') {
    const n = Number(raw)
    if (!Number.isNaN(n)) return formatCurrency(n)
  }
  const stores = product?.shopify_stores || []
  const withPrice = stores.find((s) => s.price != null && String(s.price).trim() !== '')
  if (withPrice) {
    const n = Number(withPrice.price)
    if (!Number.isNaN(n)) return formatCurrency(n)
  }
  return '-'
}

function ChannelDiffDetail() {
  const { channelId } = useParams()
  const { showToast } = useApp()
  const [loading, setLoading] = useState(true)
  const [meta, setMeta] = useState(null)
  const [fullRows, setFullRows] = useState([])
  const [rowsPerPage, setRowsPerPage] = useState(50)
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')

  const load = useCallback(async () => {
    if (!channelId) return
    try {
      setLoading(true)
      const res = await apiClient.getChannelProductsDiff(channelId, {
        diff_products_limit: FETCH_LIMIT,
      })
      setMeta({
        pim_active_count: res.pim_active_count,
        channel_products_count: res.channel_products_count,
        diff_count: res.diff_count,
        all_products_count: res.all_products_count,
        diff_products_truncated: res.diff_products_truncated,
        diff_products_limit: res.diff_products_limit,
        channel_id: res.channel_id,
        channel_name: res.channel_name,
        pim_active_uses_all_products_testing: res.pim_active_uses_all_products_testing,
        marketplace_fetch_placeholder: res.marketplace_fetch_placeholder,
      })
      setFullRows(Array.isArray(res.diff_products) ? res.diff_products : [])
      setPage(1)
    } catch (e) {
      showToast(e.message || 'Failed to load diff', 'error')
      setMeta(null)
      setFullRows([])
    } finally {
      setLoading(false)
    }
  }, [channelId, showToast])

  useEffect(() => {
    load()
  }, [load])

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return fullRows
    return fullRows.filter((p) => {
      const sku = String(p.sku ?? '').toLowerCase()
      const title = String(p.title ?? '').toLowerCase()
      return sku.includes(q) || title.includes(q)
    })
  }, [fullRows, search])

  const totalPages = Math.max(1, Math.ceil(filteredRows.length / rowsPerPage))
  const safePage = Math.min(page, totalPages)
  const pageStart = (safePage - 1) * rowsPerPage
  const displayRows = filteredRows.slice(pageStart, pageStart + rowsPerPage)

  useEffect(() => {
    setPage(1)
  }, [search, rowsPerPage])

  useEffect(() => {
    setPage((p) => Math.min(p, totalPages))
  }, [totalPages])

  const channelName = meta?.channel_name || ''

  return (
    <Container fluid className="mt-3">
      <Row className="mb-3">
        <Col>
          <Button as={Link} to="/diff-list" variant="outline-secondary" size="sm" className="mb-2">
            <i className="bi bi-arrow-left me-1" />
            All channels
          </Button>
          <h2>
            <i className="bi bi-arrow-left-right me-2 d-none d-sm-inline" />
            {channelName || 'Channel'} - diff
          </h2>
        </Col>
      </Row>

      {loading && (
        <div className="d-flex justify-content-center py-5">
          <Spinner animation="border" variant="primary" />
        </div>
      )}

      {!loading && meta && (
        <>
          {meta.marketplace_fetch_placeholder && (
            <Row className="mb-3">
              <Col>
                <div className="alert alert-warning py-2 mb-0">
                  <strong>Channel API not connected.</strong> This channel does not have{' '}
                  <code>provider</code> Set the provider on the channel to fetch real marketplace products.
                </div>
              </Col>
            </Row>
          )}
          {meta.pim_active_count === 0 && (
            <Row className="mb-3">
              <Col>
                <div className="alert alert-info py-2 mb-0">
                  <strong>No active PIM products.</strong> No products in the catalog have{' '}
                  <code>channels[&quot;{meta.channel_name}&quot;].enabled = true</code>. Enable
                  products for this channel in PIM to see them here.
                </div>
              </Col>
            </Row>
          )}
          <Row className="g-3 mb-3">
            <Col xs={6} md={3}>
              <div className="border rounded p-2 bg-light">
                <div className="small text-muted">Active</div>
                <div className="fs-5 fw-semibold">{meta.pim_active_count ?? '-'}</div>
              </div>
            </Col>
            <Col xs={6} md={3}>
              <div
                className="border rounded p-2 bg-light"
                title="SKUs your integration returns as listed on this sales channel (e.g. Temu/Amazon). Stays 0 until the channel marketplace API is connected."
              >
                <div className="small text-muted">Listed on marketplace</div>
                <div className="fs-5 fw-semibold">{meta.channel_products_count ?? '-'}</div>
              </div>
            </Col>
            <Col xs={6} md={3}>
              <div className="border rounded p-2 bg-light">
                <div className="small text-muted">Diff count</div>
                <div className="fs-5 fw-semibold">{meta.diff_count ?? '-'}</div>
              </div>
            </Col>
            <Col xs={6} md={3}>
              <div className="border rounded p-2 bg-light">
                <div className="small text-muted">Catalog total</div>
                <div className="fs-5 fw-semibold">{meta.all_products_count ?? '-'}</div>
              </div>
            </Col>
          </Row>

          <Row className="mb-3 g-2 align-items-end">
            <Col xs={12} md={4} lg={3}>
              <Form.Label className="small text-muted mb-0">Search (SKU or title)</Form.Label>
              <Form.Control
                type="search"
                size="sm"
                placeholder="Filter loaded rows…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </Col>
            <Col xs="auto">
              <Form.Label className="small text-muted mb-0">Rows per page</Form.Label>
              <Form.Select
                size="sm"
                style={{ width: 120 }}
                value={String(rowsPerPage)}
                onChange={(e) => setRowsPerPage(Number(e.target.value))}
              >
                <option value="25">25</option>
                <option value="50">50</option>
                <option value="100">100</option>
                <option value="200">200</option>
                <option value="500">500</option>
              </Form.Select>
            </Col>
            <Col xs="auto">
              <Button size="sm" variant="primary" onClick={load} disabled={loading}>
                <i className="bi bi-arrow-clockwise me-1" />
                Refresh
              </Button>
            </Col>
            <Col className="text-md-end mt-2 mt-md-0 small text-muted">
              {meta.diff_products_truncated && (
                <Badge bg="warning" text="dark" className="me-2">
                  Loaded {fullRows.length} of {meta.diff_count} diff rows (server cap)
                </Badge>
              )}
              <span>
                Showing {filteredRows.length === 0 ? 0 : pageStart + 1}–
                {Math.min(pageStart + displayRows.length, filteredRows.length)} of {filteredRows.length}
                {search.trim() ? ` (filtered from ${fullRows.length})` : ''}
              </span>
            </Col>
          </Row>

          <Row>
            <Col>
              <div className="table-responsive border rounded">
                <Table
                  hover
                  size="sm"
                  className="mb-0 align-middle"
                  style={{ tableLayout: 'fixed', width: '100%' }}
                  spellCheck={false}
                >
                  <colgroup>
                    <col style={{ width: 72 }} />
                    <col style={{ width: '10rem' }} />
                    <col />
                    <col style={{ width: '9rem' }} />
                    <col style={{ width: '6.5rem' }} />
                  </colgroup>
                  <thead className="table-light">
                    <tr>
                      <th className="text-center">Image</th>
                      <th>SKU</th>
                      <th>Title</th>
                      <th>Brand</th>
                      <th className="text-end">Price</th>
                    </tr>
                  </thead>
                  <tbody>
                    {displayRows.map((p, idx) => {
                      const imgUrl = getPrimaryProductImageUrl(p)
                      const title = p.title || '-'
                      const rowKey = p.sku != null ? String(p.sku) : `row-${pageStart + idx}`
                      const handleRowClick = () => {
                        if (p.sku) {
                          sessionStorage.setItem('openProduct', JSON.stringify(p))
                          window.open(`/products?search=${encodeURIComponent(p.sku)}`, '_blank')
                        }
                      }
                      return (
                        <tr
                          key={rowKey}
                          onClick={handleRowClick}
                          style={{ cursor: p.sku ? 'pointer' : 'default' }}
                        >
                          <td className="text-center py-1">
                            {imgUrl ? (
                              <img
                                src={apiClient.addCacheBuster(imgUrl)}
                                alt=""
                                className="rounded"
                                style={{ width: 44, height: 44, objectFit: 'cover' }}
                                onError={(e) => {
                                  e.currentTarget.style.visibility = 'hidden'
                                }}
                              />
                            ) : (
                              <div
                                className="d-inline-flex align-items-center justify-content-center rounded bg-secondary bg-opacity-25 text-muted mx-auto"
                                style={{ width: 44, height: 44 }}
                              >
                                <i className="bi bi-image" />
                              </div>
                            )}
                          </td>
                          <td
                            className="text-secondary small font-monospace text-break"
                            style={{ maxWidth: '10rem' }}
                            title={p.sku}
                          >
                            {p.sku}
                          </td>
                          <td className="text-truncate" title={title}>
                            {title}
                          </td>
                          <td className="text-truncate text-muted small" title={p.brand || ''}>
                            {p.brand || '-'}
                          </td>
                          <td className="text-end text-nowrap small">
                            {getDisplayPrice(p, channelName)}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </Table>
              </div>
              {displayRows.length === 0 && (
                <p className="text-muted mt-2 mb-0">
                  {fullRows.length === 0 ? 'No diff rows for this channel.' : 'No rows match your search.'}
                </p>
              )}
            </Col>
          </Row>

          {totalPages > 1 && (
            <Row className="mt-3">
              <Col className="d-flex justify-content-center">
                <Pagination size="sm">
                  <Pagination.Prev
                    disabled={safePage <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  />
                  {Array.from({ length: totalPages }, (_, i) => i + 1)
                    .filter(
                      (n) =>
                        n === 1 ||
                        n === totalPages ||
                        (n >= safePage - 2 && n <= safePage + 2)
                    )
                    .map((n, i, arr) => {
                      const prev = arr[i - 1]
                      const showEllipsis = prev && n - prev > 1
                      return (
                        <React.Fragment key={n}>
                          {showEllipsis && <Pagination.Ellipsis disabled />}
                          <Pagination.Item active={n === safePage} onClick={() => setPage(n)}>
                            {n}
                          </Pagination.Item>
                        </React.Fragment>
                      )
                    })}
                  <Pagination.Next
                    disabled={safePage >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  />
                </Pagination>
              </Col>
            </Row>
          )}
        </>
      )}
    </Container>
  )
}

export default ChannelDiffDetail
