import React, { useCallback, useEffect, useState } from 'react'
import { Container, Row, Col, Card, Button, Badge, Spinner } from 'react-bootstrap'
import { useAuth } from '../contexts/AuthContext'
import { useApp } from '../contexts/AppContext'
import apiClient from '../services/api'

function formatUptimeSeconds(seconds) {
  if (seconds == null || Number.isNaN(seconds)) return '—'
  const s = Math.max(0, Math.floor(Number(seconds)))
  if (s < 60) return `${s}s`
  const m = Math.floor(s / 60) % 60
  const h = Math.floor(s / 3600) % 24
  const d = Math.floor(s / 86400)
  const parts = []
  if (d) parts.push(`${d}d`)
  if (h) parts.push(`${h}h`)
  if (m) parts.push(`${m}m`)
  return parts.length ? parts.join(' ') : `${s}s`
}

/** Label for API snake_case keys; strips `_cached` for shorter Redis labels */
function humanizeStatKey(key) {
  const base = key.replace(/_cached$/, '')
  return base
    .split('_')
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1).toLowerCase())
    .join(' ')
}

function sortStatKeys(keys, priorityOrder) {
  const seen = new Set()
  const ordered = []
  for (const p of priorityOrder) {
    if (keys.includes(p)) {
      ordered.push(p)
      seen.add(p)
    }
  }
  keys
    .filter((k) => !seen.has(k))
    .sort((a, b) => a.localeCompare(b))
    .forEach((k) => ordered.push(k))
  return ordered
}

const REDIS_STATS_KEY_ORDER = [
  'connected',
  'error',
  'used_memory',
  'total_keys',
  'uptime',
]

function formatStatValue(key, value) {
  if (value === null || value === undefined) return '—'
  if (key === 'uptime' && typeof value === 'number') {
    return formatUptimeSeconds(value)
  }
  if (typeof value === 'boolean') {
    return value ? 'Yes' : 'No'
  }
  if (typeof value === 'number') {
    return String(value)
  }
  if (typeof value === 'object' && !Array.isArray(value)) {
    return (
      <pre className="mb-0 small text-wrap" style={{ maxHeight: '12rem', overflow: 'auto' }}>
        {JSON.stringify(value, null, 2)}
      </pre>
    )
  }
  if (Array.isArray(value)) {
    return (
      <pre className="mb-0 small text-wrap" style={{ maxHeight: '12rem', overflow: 'auto' }}>
        {JSON.stringify(value, null, 2)}
      </pre>
    )
  }
  if (typeof value === 'string' && value.length > 120) {
    return <span className="text-break">{value}</span>
  }
  return String(value)
}

function StatGrid({ data, priorityKeys = [] }) {
  if (!data || typeof data !== 'object') return null
  const keys = sortStatKeys(Object.keys(data), priorityKeys)
  return (
    <Row className="g-3 small">
      {keys.map((k) => {
        const v = data[k]
        if (v === undefined) return null
        let display
        if (k === 'connected') {
          display = v ? (
            <Badge bg="success">Connected</Badge>
          ) : (
            <Badge bg="secondary">Disconnected</Badge>
          )
        } else {
          display = formatStatValue(k, v)
        }
        return (
          <Col sm={6} md={4} key={k}>
            <div className="text-muted">{humanizeStatKey(k)}</div>
            <div className="fw-semibold text-break">{display}</div>
          </Col>
        )
      })}
    </Row>
  )
}

function Dashboard() {
  const { loadDashboardData, hasPermission } = useAuth()
  const { showLoading, hideLoading, showToast } = useApp()
  const isSuperAdmin = hasPermission('super_admin')
  const [dashboardData, setDashboardData] = useState({
    total: 0,
    low_stock: 0,
    out_of_stock: 0,
  })
  const [cacheStats, setCacheStats] = useState(null)
  const [cacheStatsLoading, setCacheStatsLoading] = useState(false)
  const [cacheActionLoading, setCacheActionLoading] = useState(null)
  const [lastSyncInfo, setLastSyncInfo] = useState(null)

  const loadCacheStats = useCallback(async () => {
    if (!isSuperAdmin) return
    setCacheStatsLoading(true)
    try {
      const stats = await apiClient.getApplicationCacheStats()
      setCacheStats(stats)
    } catch (error) {
      console.error('Failed to load cache stats:', error)
      showToast(error.message || 'Failed to load cache statistics', 'error')
      setCacheStats(null)
    } finally {
      setCacheStatsLoading(false)
    }
  }, [isSuperAdmin, showToast])

  useEffect(() => {
    const fetchDashboardData = async () => {
      try {
        showLoading('Loading dashboard...')
        const data = await loadDashboardData()
        setDashboardData(data)
      } catch (error) {
        console.error('Failed to load dashboard data:', error)
      } finally {
        hideLoading()
      }
    }

    fetchDashboardData()
  }, [loadDashboardData, showLoading, hideLoading])

  useEffect(() => {
    loadCacheStats()
  }, [loadCacheStats])

  return (
    <Container fluid className="mt-3">
      <Row>
        <Col xs={12}>
          <h2>
            <i className="bi bi-house me-2"></i>
            Dashboard
          </h2>
          <p className="text-muted">Welcome to Product Manager</p>
        </Col>
      </Row>

      <Row>
        <Col md={4} className="mb-3">
          <Card className="text-white bg-primary">
            <Card.Body>
              <Card.Title>Total Products</Card.Title>
              <h2>{dashboardData.total || 0}</h2>
            </Card.Body>
          </Card>
        </Col>
        <Col md={4} className="mb-3">
          <Card className="text-white bg-warning">
            <Card.Body>
              <Card.Title>Low Stock</Card.Title>
              <h2>{dashboardData.low_stock || 0}</h2>
            </Card.Body>
          </Card>
        </Col>
        <Col md={4} className="mb-3">
          <Card className="text-white bg-danger">
            <Card.Body>
              <Card.Title>Out of Stock</Card.Title>
              <h2>{dashboardData.out_of_stock || 0}</h2>
            </Card.Body>
          </Card>
        </Col>
      </Row>

      {isSuperAdmin && (
        <Row className="mt-2">
          <Col xs={12}>
            <Card>
              <Card.Header className="d-flex flex-wrap align-items-center justify-content-between gap-2">
                <span>
                  <i className="bi bi-database me-2"></i>
                  Application cache (Redis)
                </span>
                <div className="d-flex flex-wrap gap-2">
                  <Button
                    variant="outline-secondary"
                    size="sm"
                    onClick={loadCacheStats}
                    disabled={cacheStatsLoading || cacheActionLoading}
                  >
                    {cacheStatsLoading ? (
                      <>
                        <Spinner animation="border" size="sm" className="me-1" />
                        Refreshing
                      </>
                    ) : (
                      <>
                        <i className="bi bi-arrow-clockwise me-1"></i>
                        Refresh stats
                      </>
                    )}
                  </Button>
                  <Button
                    variant="outline-primary"
                    size="sm"
                    disabled={cacheStatsLoading || cacheActionLoading === 'sync'}
                    onClick={async () => {
                      if (
                        !window.confirm(
                          'Sync all data from Firebase into Redis? This can take a while on large datasets.'
                        )
                      ) {
                        return
                      }
                      setCacheActionLoading('sync')
                      try {
                        const res = await apiClient.syncAllApplicationCache()
                        showToast(res.message || 'Cache synced successfully', 'success')
                        setLastSyncInfo({
                          stats: res.stats && typeof res.stats === 'object' ? res.stats : {},
                          updated_by: res.updated_by,
                          message: res.message,
                          at: new Date().toISOString(),
                        })
                        await loadCacheStats()
                      } catch (error) {
                        showToast(error.message || 'Failed to sync cache', 'error')
                      } finally {
                        setCacheActionLoading(null)
                      }
                    }}
                  >
                    {cacheActionLoading === 'sync' ? (
                      <>
                        <Spinner animation="border" size="sm" className="me-1" />
                        Syncing…
                      </>
                    ) : (
                      <>
                        <i className="bi bi-cloud-download me-1"></i>
                        Sync from Firebase
                      </>
                    )}
                  </Button>
                  <Button
                    variant="outline-danger"
                    size="sm"
                    disabled={cacheStatsLoading || cacheActionLoading === 'clear'}
                    onClick={async () => {
                      if (
                        !window.confirm(
                          'Clear all application cache in Redis? Users may experience slower loads until caches refill.'
                        )
                      ) {
                        return
                      }
                      setCacheActionLoading('clear')
                      try {
                        const res = await apiClient.clearApplicationCache()
                        showToast(res.message || 'Cache cleared', 'success')
                        await loadCacheStats()
                      } catch (error) {
                        showToast(error.message || 'Failed to clear cache', 'error')
                      } finally {
                        setCacheActionLoading(null)
                      }
                    }}
                  >
                    {cacheActionLoading === 'clear' ? (
                      <>
                        <Spinner animation="border" size="sm" className="me-1" />
                        Clearing…
                      </>
                    ) : (
                      <>
                        <i className="bi bi-trash me-1"></i>
                        Clear cache
                      </>
                    )}
                  </Button>
                </div>
              </Card.Header>
              <Card.Body>
                {cacheStatsLoading && !cacheStats ? (
                  <div className="text-muted d-flex align-items-center">
                    <Spinner animation="border" size="sm" className="me-2" />
                    Loading cache statistics…
                  </div>
                ) : cacheStats ? (
                  <>
                    <h6 className="text-muted text-uppercase small mb-3">Redis snapshot</h6>
                    <StatGrid data={cacheStats} priorityKeys={REDIS_STATS_KEY_ORDER} />

                    {lastSyncInfo && (
                      <>
                        <hr className="my-4" />
                        <h6 className="text-muted text-uppercase small mb-2">
                          Last Firebase → Redis sync
                        </h6>
                        <div className="small text-muted mb-3">
                          {lastSyncInfo.message && (
                            <div>
                              <span className="fw-semibold text-body">Message: </span>
                              {lastSyncInfo.message}
                            </div>
                          )}
                          {lastSyncInfo.updated_by && (
                            <div>
                              <span className="fw-semibold text-body">Updated by: </span>
                              {lastSyncInfo.updated_by}
                            </div>
                          )}
                          {lastSyncInfo.at && (
                            <div>
                              <span className="fw-semibold text-body">Completed: </span>
                              {new Date(lastSyncInfo.at).toLocaleString()}
                            </div>
                          )}
                        </div>
                        {Object.keys(lastSyncInfo.stats || {}).length > 0 ? (
                          <StatGrid data={lastSyncInfo.stats} priorityKeys={[]} />
                        ) : (
                          <p className="text-muted small mb-0">No sync counters in response.</p>
                        )}
                      </>
                    )}
                  </>
                ) : (
                  <p className="text-muted mb-0">No cache statistics available.</p>
                )}
              </Card.Body>
            </Card>
          </Col>
        </Row>
      )}
    </Container>
  )
}

export default Dashboard

