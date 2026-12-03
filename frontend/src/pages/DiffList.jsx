import React, { useState, useEffect, useMemo } from 'react'
import { Container, Row, Col, Card, Form, Spinner, Pagination } from 'react-bootstrap'
import { Link } from 'react-router-dom'
import apiClient from '../services/api'
import { useApp } from '../contexts/AppContext'
import { getCountryFlag } from '../utils/countryUtils'

/** More tiles per page; row height is shared via 1fr so the grid fills the viewport */
const ITEMS_PER_PAGE = 36

const PAGE_HEIGHT = 'calc(100dvh - 3.5rem)'

/** e.g. "DE Germany" → code + name; otherwise single label */
function parseChannelCountry(raw) {
  const s = String(raw ?? '').trim()
  if (!s) return null
  const tokens = s.split(/\s+/).filter(Boolean)
  if (tokens.length >= 2 && /^[A-Za-z]{2}$/.test(tokens[0])) {
    return { code: tokens[0].toUpperCase(), name: tokens.slice(1).join(' ') }
  }
  return { code: null, name: s }
}

/** Fixed-height country block so every card lines up (flag + code row, name row). */
function CountryBlock({ country }) {
  const pc = parseChannelCountry(country)
  if (!pc) return null
  const flag = getCountryFlag(pc.name)
  return (
    <div
      className="w-100 px-1 mt-1 flex-shrink-0 d-flex flex-column align-items-center justify-content-center"
      style={{
        height: '3rem',
        flexShrink: 0,
      }}
    >
      <div
        className="d-flex align-items-center justify-content-center gap-2"
        style={{ lineHeight: 1, minHeight: '1rem' }}
      >
        <span className="flex-shrink-0" style={{ fontSize: '0.95rem' }} aria-hidden>
          {flag}
        </span>
        {pc.code ? (
          <span
            className="flex-shrink-0 font-monospace text-white-50"
            style={{
              fontSize: '0.68rem',
              letterSpacing: '0.14em',
              minWidth: '2ch',
              textAlign: 'center',
            }}
          >
            {pc.code}
          </span>
        ) : null}
      </div>
      <div
        className="text-white-50 text-truncate w-100 text-center px-1"
        style={{ fontSize: '0.75rem', lineHeight: 1.2, maxWidth: '100%' }}
        title={pc.name}
      >
        {pc.name}
      </div>
    </div>
  )
}

function DiffList() {
  const { showToast } = useApp()
  const [channels, setChannels] = useState([])
  const [loading, setLoading] = useState(true)
  const [searchTerm, setSearchTerm] = useState('')
  const [currentPage, setCurrentPage] = useState(1)

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        setLoading(true)
        const res = await apiClient.getChannels({ limit: 1000 })
        if (!cancelled) {
          setChannels(res.channels || [])
        }
      } catch (e) {
        if (!cancelled) {
          showToast(e.message || 'Failed to load channels', 'error')
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    })()
    return () => {
      cancelled = true
    }
  }, [showToast])

  const filtered = useMemo(() => {
    const q = searchTerm.trim().toLowerCase()
    if (!q) return channels
    return channels.filter(
      (c) =>
        (c.name && c.name.toLowerCase().includes(q)) ||
        (c.description && c.description.toLowerCase().includes(q)) ||
        (c.country && c.country.toLowerCase().includes(q))
    )
  }, [channels, searchTerm])

  useEffect(() => {
    setCurrentPage(1)
  }, [searchTerm])

  const totalPages = Math.max(1, Math.ceil(filtered.length / ITEMS_PER_PAGE))
  const page = Math.min(currentPage, totalPages)
  const start = (page - 1) * ITEMS_PER_PAGE
  const pageRows = filtered.slice(start, start + ITEMS_PER_PAGE)

  const gridStyle = {
    flex: '1 1 auto',
    minHeight: 0,
    overflowY: 'auto',
    overflowX: 'hidden',
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 152px), 1fr))',
    /* Share vertical space; floor keeps title + country + action from overlapping */
    gridAutoRows: 'minmax(11.5rem, 1fr)',
    gap: '0.45rem',
    alignContent: 'stretch',
    alignItems: 'stretch',
  }

  const titleSlotStyle = {
    width: '100%',
    maxWidth: '100%',
    textAlign: 'center',
    overflowWrap: 'anywhere',
    wordBreak: 'break-word',
    display: '-webkit-box',
    WebkitLineClamp: 2,
    WebkitBoxOrient: 'vertical',
    overflow: 'hidden',
    minHeight: '2.85em',
    maxHeight: '2.85em',
    flexShrink: 0,
    fontSize: 'clamp(0.88rem, 0.72rem + 0.55vmin, 1.05rem)',
    lineHeight: 1.35,
    fontWeight: 700,
    color: '#ffffff',
    textShadow: '0 0 1px rgba(0,0,0,0.85), 0 1px 2px rgba(0,0,0,0.55)',
    marginTop: '0.35rem',
  }

  if (loading) {
    return (
      <Container
        fluid
        className="px-3 pt-2 d-flex justify-content-center align-items-center"
        style={{ height: PAGE_HEIGHT, maxHeight: PAGE_HEIGHT, boxSizing: 'border-box' }}
      >
        <Spinner animation="border" role="status" variant="primary">
          <span className="visually-hidden">Loading…</span>
        </Spinner>
      </Container>
    )
  }

  return (
    <Container
      fluid
      className="px-3 pt-2 pb-2 d-flex flex-column overflow-hidden"
      style={{
        height: PAGE_HEIGHT,
        maxHeight: PAGE_HEIGHT,
        boxSizing: 'border-box',
      }}
    >
      <Row className="mb-1 flex-shrink-0 g-1">
        <Col>
          <h2 className="h5 mb-0">
            <i className="bi bi-list-check me-2" />
            Diff list
          </h2>
          <p className="text-muted small mb-0 text-truncate" title="Compare PIM activation vs marketplace listing">
            Compare PIM activation with marketplace listing (API stub).
          </p>
        </Col>
      </Row>
      <Row className="mb-1 flex-shrink-0">
        <Col md={5} lg={3}>
          <Form.Control
            type="search"
            size="sm"
            placeholder="Search channels…"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </Col>
      </Row>

      <div style={gridStyle}>
        {pageRows.map((ch) => (
          <Card
            key={ch.id}
            as={Link}
            to={`/diff-list/${ch.id}`}
            className="min-width-0 h-100 text-decoration-none shadow-sm border-secondary border-opacity-25 w-100 bg-dark text-light"
          >
            <Card.Body className="d-flex flex-column h-100 p-2 min-width-0 align-items-stretch">
              {/* Fills extra row height; logo scales up inside */}
              <div
                className="flex-grow-1 w-100 d-flex align-items-center justify-content-center py-1"
                style={{ minHeight: 0 }}
              >
                {ch.image_url ? (
                  <img
                    src={ch.image_url}
                    alt=""
                    className="rounded"
                    style={{
                      maxWidth: 'min(100%, 200px)',
                      maxHeight: '100%',
                      width: 'auto',
                      height: 'auto',
                      objectFit: 'contain',
                    }}
                  />
                ) : (
                  <div
                    className="rounded bg-secondary d-flex align-items-center justify-content-center text-white"
                    style={{
                      width: 'min(72%, 120px)',
                      aspectRatio: '1',
                      maxHeight: '100%',
                    }}
                  >
                    <i className="bi bi-shop fs-2" />
                  </div>
                )}
              </div>

              <div className="min-width-0 w-100 px-1" style={titleSlotStyle} title={ch.name}>
                {ch.name}
              </div>

              {ch.country ? <CountryBlock country={ch.country} /> : (
                <div style={{ height: '3rem', flexShrink: 0 }} aria-hidden />
              )}

              <span
                className="w-100 flex-shrink-0 rounded-1 py-1 small fw-bold text-center mt-1"
                style={{
                  color: '#5eead4',
                  borderTop: '1px solid rgba(94, 234, 212, 0.35)',
                  letterSpacing: '0.02em',
                }}
              >
                Open diff <i className="bi bi-chevron-right" />
              </span>
            </Card.Body>
          </Card>
        ))}
      </div>

      {filtered.length === 0 && (
        <p className="text-muted small mb-0 flex-shrink-0">No channels match your search.</p>
      )}

      <div className="d-flex justify-content-center pt-1 pb-0 flex-shrink-0 border-top border-secondary border-opacity-25 mt-auto">
        {totalPages > 1 ? (
          <Pagination size="sm" className="mb-0">
            <Pagination.Prev disabled={page <= 1} onClick={() => setCurrentPage((p) => Math.max(1, p - 1))} />
            {Array.from({ length: totalPages }, (_, i) => i + 1)
              .filter((n) => n === 1 || n === totalPages || Math.abs(n - page) <= 1)
              .map((n, idx, arr) => {
                const prev = arr[idx - 1]
                const showEllipsis = prev && n - prev > 1
                return (
                  <React.Fragment key={n}>
                    {showEllipsis && <Pagination.Ellipsis disabled />}
                    <Pagination.Item active={n === page} onClick={() => setCurrentPage(n)}>
                      {n}
                    </Pagination.Item>
                  </React.Fragment>
                )
              })}
            <Pagination.Next
              disabled={page >= totalPages}
              onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
            />
          </Pagination>
        ) : (
          <span className="text-muted small">Page 1 of 1</span>
        )}
      </div>
    </Container>
  )
}

export default DiffList
