import React, { useState, useEffect, useMemo } from 'react'
import { Modal, Button, Table, Form, InputGroup, Badge, Pagination, Collapse } from 'react-bootstrap'
import apiClient from '../../services/api'
import { useApp } from '../../contexts/AppContext'

const ITEMS_PER_PAGE = 50

function CommissionsModal({ show, onHide, channel, onSave }) {
  const { showToast } = useApp()
  const [categories, setCategories] = useState({})
  const [commissions, setCommissions] = useState({})
  const [searchTerm, setSearchTerm] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [sortBy, setSortBy] = useState('name') // 'name' or 'commission'
  const [sortOrder, setSortOrder] = useState('asc') // 'asc' or 'desc'
  const [currentPage, setCurrentPage] = useState(1)
  const [expandedRows, setExpandedRows] = useState(new Set())
  const [activeFilter, setActiveFilter] = useState('all') // 'all', 'with_commission', 'with_conditions'
  
  // Snapshot of commissions for sorting - only updates when user clicks sort
  const [sortSnapshot, setSortSnapshot] = useState({})

  useEffect(() => {
    if (show && channel) {
      loadData()
      setCurrentPage(1)
      setExpandedRows(new Set())
      setActiveFilter('all')
    }
  }, [show, channel])

  useEffect(() => {
    setCurrentPage(1)
  }, [searchTerm, sortBy, sortOrder, activeFilter])

  const createDefaultCommission = (name) => ({
    name,
    percentage: 20,
    conditions: {
      selling_price_less_than: {
        value: null,
        commision: null,
      },
      selling_price_greater_than: {
        value: null,
        commision: null,
      },
    }
  })

  const loadData = async () => {
    try {
      setLoading(true)
      const categoriesData = await apiClient.getCommissionCategories()
      setCategories(categoriesData)

      let channelData = channel
      if (channel?.id) {
        try {
          channelData = await apiClient.getChannel(channel.id)
        } catch (e) {
          console.warn('Could not fetch fresh channel data, using cached:', e)
        }
      }
      
      const initialCommissions = {}
      Object.entries(categoriesData).forEach(([catId, catName]) => {
        const existingCommission = channelData?.commisions?.[catId]
        if (existingCommission) {
          initialCommissions[catId] = {
            name: existingCommission.name || catName,
            percentage: existingCommission.percentage ?? 20,
            conditions: {
              selling_price_less_than: {
                value: existingCommission.conditions?.selling_price_less_than?.value ?? null,
                commision: existingCommission.conditions?.selling_price_less_than?.commision ?? null,
              },
              selling_price_greater_than: {
                value: existingCommission.conditions?.selling_price_greater_than?.value ?? null,
                commision: existingCommission.conditions?.selling_price_greater_than?.commision ?? null,
              },
            }
          }
        } else {
          initialCommissions[catId] = createDefaultCommission(catName)
        }
      })
      setCommissions(initialCommissions)
      setSortSnapshot(initialCommissions)
    } catch (error) {
      console.error('Failed to load commission categories:', error)
      showToast('Failed to load commission categories', 'error')
    } finally {
      setLoading(false)
    }
  }

  const handlePercentageChange = (categoryId, value) => {
    let numValue = parseFloat(value)
    if (isNaN(numValue)) numValue = 0
    numValue = Math.max(0, Math.min(100, numValue))
    
    setCommissions(prev => ({
      ...prev,
      [categoryId]: {
        ...prev[categoryId],
        percentage: numValue
      }
    }))
  }

  const handleConditionChange = (categoryId, conditionType, field, value) => {
    setCommissions(prev => {
      const current = prev[categoryId]
      let parsedValue = value === '' || value === null ? null : (field === 'value' ? parseFloat(value) : parseInt(value, 10))

      if (field === 'commision' && parsedValue !== null) {
        parsedValue = Math.max(0, Math.min(100, parsedValue))
      }

      if (field === 'value' && parsedValue !== null && parsedValue < 0) {
        parsedValue = 0
      }
      
      return {
        ...prev,
        [categoryId]: {
          ...current,
          conditions: {
            ...current.conditions,
            [conditionType]: {
              ...current.conditions[conditionType],
              [field]: isNaN(parsedValue) ? null : parsedValue
            }
          }
        }
      }
    })
  }

  const toggleRow = (categoryId) => {
    setExpandedRows(prev => {
      const newSet = new Set(prev)
      if (newSet.has(categoryId)) {
        newSet.delete(categoryId)
      } else {
        newSet.add(categoryId)
      }
      return newSet
    })
  }

  const handleSave = async () => {
    try {
      setSaving(true)

      const commisionsData = {}
      Object.keys(categories).forEach(catId => {
        const commission = commissions[catId]
        commisionsData[catId] = {
          name: categories[catId],
          percentage: commission?.percentage ?? 20,
          conditions: {
            selling_price_less_than: {
              value: commission?.conditions?.selling_price_less_than?.value ?? null,
              commision: commission?.conditions?.selling_price_less_than?.commision ?? null,
            },
            selling_price_greater_than: {
              value: commission?.conditions?.selling_price_greater_than?.value ?? null,
              commision: commission?.conditions?.selling_price_greater_than?.commision ?? null,
            },
          }
        }
      })
      
      await onSave(commisionsData)

      setSortSnapshot({ ...commissions })

      await loadData()
    } catch (error) {
      console.error('Failed to save commissions:', error)
      showToast('Failed to save commissions', 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleSortClick = (column) => {
    setSortSnapshot({ ...commissions })

    if (sortBy === column) {
      setSortOrder(prev => prev === 'asc' ? 'desc' : 'asc')
    } else {
      setSortBy(column)
      setSortOrder(column === 'commission' ? 'desc' : 'asc')
    }
  }

  const filteredAndSortedCategories = useMemo(() => {
    let entries = Object.entries(categories)

    if (activeFilter === 'with_commission') {
      entries = entries.filter(([id]) => (commissions[id]?.percentage ?? 0) > 0)
    } else if (activeFilter === 'with_conditions') {
      entries = entries.filter(([id]) => {
        const c = commissions[id]
        if (!c) return false
        const lessThan = c.conditions?.selling_price_less_than
        const greaterThan = c.conditions?.selling_price_greater_than
        return (lessThan?.value !== null && lessThan?.commision !== null) ||
               (greaterThan?.value !== null && greaterThan?.commision !== null)
      })
    }

    if (searchTerm) {
      const search = searchTerm.toLowerCase()
      entries = entries.filter(([id, name]) => 
        name.toLowerCase().includes(search) || 
        id.includes(search)
      )
    }
    
    // Sort using sortSnapshot for commission values
    entries.sort((a, b) => {
      if (sortBy === 'commission') {
        const commA = sortSnapshot[a[0]]?.percentage ?? 0
        const commB = sortSnapshot[b[0]]?.percentage ?? 0
        return sortOrder === 'asc' ? commA - commB : commB - commA
      } else {
        const result = a[1].localeCompare(b[1])
        return sortOrder === 'asc' ? result : -result
      }
    })
    
    return entries
  }, [categories, searchTerm, sortBy, sortOrder, sortSnapshot, activeFilter, commissions])

  const totalPages = Math.ceil(filteredAndSortedCategories.length / ITEMS_PER_PAGE)
  const paginatedCategories = useMemo(() => {
    const startIndex = (currentPage - 1) * ITEMS_PER_PAGE
    return filteredAndSortedCategories.slice(startIndex, startIndex + ITEMS_PER_PAGE)
  }, [filteredAndSortedCategories, currentPage])

  const { nonZeroCount, withConditionsCount } = useMemo(() => {
    let nonZero = 0
    let withCond = 0
    Object.values(commissions).forEach(c => {
      if (c.percentage > 0) nonZero++
      const lessThan = c.conditions?.selling_price_less_than
      const greaterThan = c.conditions?.selling_price_greater_than
      if ((lessThan?.value !== null && lessThan?.commision !== null) ||
          (greaterThan?.value !== null && greaterThan?.commision !== null)) {
        withCond++
      }
    })
    return { nonZeroCount: nonZero, withConditionsCount: withCond }
  }, [commissions])

  const hasCondition = (categoryId) => {
    const c = commissions[categoryId]
    if (!c) return false
    const lessThan = c.conditions?.selling_price_less_than
    const greaterThan = c.conditions?.selling_price_greater_than
    return (lessThan?.value !== null && lessThan?.commision !== null) ||
           (greaterThan?.value !== null && greaterThan?.commision !== null)
  }

  const getSortIcon = (column) => {
    if (sortBy !== column) return <i className="bi bi-arrow-down-up text-muted ms-1"></i>
    return sortOrder === 'asc' 
      ? <i className="bi bi-sort-up ms-1"></i>
      : <i className="bi bi-sort-down ms-1"></i>
  }

  const renderPagination = () => {
    if (totalPages <= 1) return null

    const items = []
    const maxVisiblePages = 5
    let startPage = Math.max(1, currentPage - Math.floor(maxVisiblePages / 2))
    let endPage = Math.min(totalPages, startPage + maxVisiblePages - 1)
    
    if (endPage - startPage + 1 < maxVisiblePages) {
      startPage = Math.max(1, endPage - maxVisiblePages + 1)
    }

    items.push(
      <Pagination.First key="first" onClick={() => setCurrentPage(1)} disabled={currentPage === 1} />,
      <Pagination.Prev key="prev" onClick={() => setCurrentPage(p => Math.max(1, p - 1))} disabled={currentPage === 1} />
    )

    if (startPage > 1) {
      items.push(<Pagination.Ellipsis key="ellipsis-start" disabled />)
    }

    for (let i = startPage; i <= endPage; i++) {
      items.push(
        <Pagination.Item key={i} active={i === currentPage} onClick={() => setCurrentPage(i)}>
          {i}
        </Pagination.Item>
      )
    }

    if (endPage < totalPages) {
      items.push(<Pagination.Ellipsis key="ellipsis-end" disabled />)
    }

    items.push(
      <Pagination.Next key="next" onClick={() => setCurrentPage(p => Math.min(totalPages, p + 1))} disabled={currentPage === totalPages} />,
      <Pagination.Last key="last" onClick={() => setCurrentPage(totalPages)} disabled={currentPage === totalPages} />
    )

    return <Pagination size="sm" className="mb-0">{items}</Pagination>
  }

  const renderConditionsRow = (categoryId) => {
    const commission = commissions[categoryId]
    if (!commission) return null

    const lessThan = commission.conditions?.selling_price_less_than || { value: null, commision: null }
    const greaterThan = commission.conditions?.selling_price_greater_than || { value: null, commision: null }

    return (
      <Collapse in={expandedRows.has(categoryId)}>
        <tr>
          <td colSpan="4" className="bg-light border-0 py-2 px-3">
            <div className="ps-4 pe-2">
              <div className="small text-muted mb-2">
                <i className="bi bi-sliders me-1"></i>
                Price-based commission overrides (optional)
              </div>
              
              <div className="d-flex flex-wrap gap-4">
                <div className="flex-grow-1" style={{ minWidth: '280px' }}>
                  <div className="d-flex align-items-center gap-2 p-2 border rounded bg-white">
                    <span className="text-muted small" style={{ minWidth: '90px' }}>
                      <i className="bi bi-arrow-down-circle text-info me-1"></i>
                      Price &lt;
                    </span>
                    <InputGroup size="sm" style={{ width: '120px' }}>
                      <Form.Control
                        type="number"
                        min="0"
                        step="0.01"
                        placeholder="Value"
                        value={lessThan.value ?? ''}
                        onChange={(e) => handleConditionChange(categoryId, 'selling_price_less_than', 'value', e.target.value)}
                      />
                      <InputGroup.Text>€</InputGroup.Text>
                    </InputGroup>
                    <i className="bi bi-arrow-right text-muted"></i>
                    <InputGroup size="sm" style={{ width: '100px' }}>
                      <Form.Control
                        type="number"
                        min="0"
                        max="100"
                        step="1"
                        placeholder="%"
                        value={lessThan.commision ?? ''}
                        onChange={(e) => handleConditionChange(categoryId, 'selling_price_less_than', 'commision', e.target.value)}
                      />
                      <InputGroup.Text>%</InputGroup.Text>
                    </InputGroup>
                  </div>
                </div>

                <div className="flex-grow-1" style={{ minWidth: '280px' }}>
                  <div className="d-flex align-items-center gap-2 p-2 border rounded bg-white">
                    <span className="text-muted small" style={{ minWidth: '90px' }}>
                      <i className="bi bi-arrow-up-circle text-warning me-1"></i>
                      Price &gt;
                    </span>
                    <InputGroup size="sm" style={{ width: '120px' }}>
                      <Form.Control
                        type="number"
                        min="0"
                        step="0.01"
                        placeholder="Value"
                        value={greaterThan.value ?? ''}
                        onChange={(e) => handleConditionChange(categoryId, 'selling_price_greater_than', 'value', e.target.value)}
                      />
                      <InputGroup.Text>€</InputGroup.Text>
                    </InputGroup>
                    <i className="bi bi-arrow-right text-muted"></i>
                    <InputGroup size="sm" style={{ width: '100px' }}>
                      <Form.Control
                        type="number"
                        min="0"
                        max="100"
                        step="1"
                        placeholder="%"
                        value={greaterThan.commision ?? ''}
                        onChange={(e) => handleConditionChange(categoryId, 'selling_price_greater_than', 'commision', e.target.value)}
                      />
                      <InputGroup.Text>%</InputGroup.Text>
                    </InputGroup>
                  </div>
                </div>
              </div>
              
              <div className="small text-muted mt-2 fst-italic">
                Leave fields empty to disable the condition. Conditions override the default commission when product selling price matches.
              </div>
            </div>
          </td>
        </tr>
      </Collapse>
    )
  }

  return (
    <Modal show={show} onHide={onHide} size="xl">
      <Modal.Header closeButton>
        <Modal.Title>
          <i className="bi bi-percent me-2"></i>
          Category Commissions - {channel?.name}
        </Modal.Title>
      </Modal.Header>
      <Modal.Body>
        {loading ? (
          <div className="text-center py-5">
            <div className="spinner-border text-primary" role="status">
              <span className="visually-hidden">Loading...</span>
            </div>
          </div>
        ) : (
          <>
            <div className="d-flex justify-content-between align-items-center mb-3 flex-wrap gap-2">
              <div className="d-flex align-items-center gap-3 flex-wrap">
                <Form.Control
                  type="text"
                  placeholder="Search categories..."
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  style={{ width: '300px' }}
                />
                <Badge 
                  bg={activeFilter === 'all' ? 'info' : 'secondary'}
                  style={{ cursor: 'pointer' }}
                  onClick={() => setActiveFilter('all')}
                  title="Show all categories"
                >
                  {Object.keys(categories).length} categories
                </Badge>
                <Badge 
                  bg={activeFilter === 'with_commission' ? 'success' : 'secondary'}
                  style={{ cursor: 'pointer' }}
                  onClick={() => setActiveFilter(activeFilter === 'with_commission' ? 'all' : 'with_commission')}
                  title="Filter by categories with commission"
                >
                  {nonZeroCount} with commission
                </Badge>
                <Badge 
                  bg={activeFilter === 'with_conditions' ? 'warning' : 'secondary'}
                  text={activeFilter === 'with_conditions' ? 'dark' : undefined}
                  style={{ cursor: 'pointer' }}
                  onClick={() => setActiveFilter(activeFilter === 'with_conditions' ? 'all' : 'with_conditions')}
                  title="Filter by categories with conditions"
                >
                  {withConditionsCount} with conditions
                </Badge>
              </div>
              <div className="d-flex align-items-center gap-2">
                {activeFilter !== 'all' && (
                  <Badge bg="light" text="dark" className="border">
                    Showing {filteredAndSortedCategories.length} filtered
                    <i 
                      className="bi bi-x-circle ms-1" 
                      style={{ cursor: 'pointer' }} 
                      onClick={() => setActiveFilter('all')}
                      title="Clear filter"
                    ></i>
                  </Badge>
                )}
                <span className="text-muted small">
                  Page {currentPage} of {totalPages || 1}
                </span>
              </div>
            </div>
            
            <div style={{ maxHeight: '55vh', overflowY: 'auto' }}>
              <Table striped hover size="sm" className="commission-table">
                <thead style={{ position: 'sticky', top: 0, zIndex: 1 }} className="bg-body">
                  <tr>
                    <th style={{ width: '50px', background: 'inherit' }}></th>
                    <th style={{ width: '100px', background: 'inherit' }}>Category ID</th>
                    <th 
                      style={{ cursor: 'pointer', userSelect: 'none', background: 'inherit' }}
                      onClick={() => handleSortClick('name')}
                    >
                      Category Name {getSortIcon('name')}
                    </th>
                    <th 
                      style={{ width: '150px', cursor: 'pointer', userSelect: 'none', background: 'inherit' }} 
                      className="text-end"
                      onClick={() => handleSortClick('commission')}
                    >
                      Commission {getSortIcon('commission')}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {paginatedCategories.map(([categoryId, categoryName]) => (
                    <React.Fragment key={categoryId}>
                      <tr 
                        className={expandedRows.has(categoryId) ? 'table-active' : ''}
                        style={{ cursor: 'pointer' }}
                      >
                        <td 
                          className="text-center"
                          onClick={() => toggleRow(categoryId)}
                        >
                          {hasCondition(categoryId) ? (
                            <i className={`bi ${expandedRows.has(categoryId) ? 'bi-chevron-down' : 'bi-chevron-right'} text-warning`}></i>
                          ) : (
                            <i className={`bi ${expandedRows.has(categoryId) ? 'bi-chevron-down' : 'bi-chevron-right'} text-muted`}></i>
                          )}
                        </td>
                        <td onClick={() => toggleRow(categoryId)}>
                          <code className="text-muted">{categoryId}</code>
                        </td>
                        <td onClick={() => toggleRow(categoryId)}>
                          <span title={categoryName}>
                            {categoryName.length > 70 
                              ? categoryName.substring(0, 70) + '...' 
                              : categoryName}
                          </span>
                          {hasCondition(categoryId) && (
                            <Badge bg="warning" text="dark" className="ms-2" style={{ fontSize: '0.65em' }}>
                              <i className="bi bi-sliders me-1"></i>
                              conditions
                            </Badge>
                          )}
                        </td>
                        <td onClick={(e) => e.stopPropagation()}>
                          <InputGroup size="sm">
                            <Form.Control
                              type="number"
                              min="0"
                              max="100"
                              step="0.1"
                              value={commissions[categoryId]?.percentage ?? 20}
                              onChange={(e) => handlePercentageChange(categoryId, e.target.value)}
                              disabled={hasCondition(categoryId)}
                              readOnly={hasCondition(categoryId)}
                              style={{ 
                                textAlign: 'right',
                                backgroundColor: hasCondition(categoryId) ? '#505961' : undefined,
                                color: hasCondition(categoryId) ? '#f7fafc' : undefined,
                                cursor: hasCondition(categoryId) ? 'not-allowed' : undefined
                              }}
                            />
                            <InputGroup.Text 
                              style={{
                                backgroundColor: hasCondition(categoryId) ? '#505961' : undefined,
                                color: hasCondition(categoryId) ? '#f7fafc' : undefined
                              }}
                            >
                              %
                            </InputGroup.Text>
                          </InputGroup>
                        </td>
                      </tr>
                      {renderConditionsRow(categoryId)}
                    </React.Fragment>
                  ))}
                </tbody>
              </Table>
            </div>
            
            {filteredAndSortedCategories.length === 0 && (
              <div className="text-center py-4 text-muted">
                <i className="bi bi-search me-2"></i>
                No categories found matching "{searchTerm}"
              </div>
            )}

            {totalPages > 1 && (
              <div className="d-flex justify-content-center mt-3">
                {renderPagination()}
              </div>
            )}
          </>
        )}
      </Modal.Body>
      <Modal.Footer>
        <Button variant="secondary" onClick={onHide} disabled={saving}>
          Cancel
        </Button>
        <Button variant="primary" onClick={handleSave} disabled={loading || saving}>
          {saving ? (
            <>
              <span className="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>
              Saving...
            </>
          ) : (
            <>
              <i className="bi bi-check-lg me-1"></i>
              Save Commissions
            </>
          )}
        </Button>
      </Modal.Footer>
    </Modal>
  )
}

export default CommissionsModal
