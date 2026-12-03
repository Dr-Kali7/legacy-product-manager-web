import React, { useState, useEffect, useMemo } from 'react'
import { Container, Row, Col, Card, Form, Button, Tabs, Tab, Table } from 'react-bootstrap'
import { useSettings } from '../contexts/SettingsContext'
import { useApp } from '../contexts/AppContext'
import { useAuth } from '../contexts/AuthContext'
import apiClient from '../services/api'
import ExternalAccessSettings from '../components/settings/ExternalAccessSettings'
import {
  formatMetafieldLabel,
  getMetafieldTypeLabel,
  metafieldTypeSupportsChoices,
  normalizeCategoryMetafieldDefinition,
  normalizeCategoryMetafieldIds,
  normalizeCategoryMetafields,
} from '../utils/metafieldTypes'
import MetafieldsSettingsTab from '../components/settings/MetafieldsSettingsTab'

const getCategoryIdMeta = (categoryId) => {
  const value = String(categoryId || '')
  const [baseId, childSuffix] = value.split('-', 2)
  const childNumber = childSuffix && /^\d+$/.test(childSuffix) ? Number(childSuffix) : null

  return {
    value,
    baseId,
    childSuffix: childSuffix || '',
    childNumber,
    isSyntheticChild: Boolean(childSuffix),
  }
}

const compareCategoryDisplayOrder = (a, b) => {
  const aMeta = getCategoryIdMeta(a.id)
  const bMeta = getCategoryIdMeta(b.id)

  const baseCompare = aMeta.baseId.localeCompare(bMeta.baseId, undefined, { numeric: true })
  if (baseCompare !== 0) {
    return baseCompare
  }

  if (aMeta.isSyntheticChild !== bMeta.isSyntheticChild) {
    return aMeta.isSyntheticChild ? 1 : -1
  }

  if (aMeta.childNumber !== null && bMeta.childNumber !== null && aMeta.childNumber !== bMeta.childNumber) {
    return aMeta.childNumber - bMeta.childNumber
  }

  if (aMeta.childSuffix !== bMeta.childSuffix) {
    return aMeta.childSuffix.localeCompare(bMeta.childSuffix, undefined, { numeric: true })
  }

  return (a.name || '').localeCompare(b.name || '', undefined, { numeric: true })
}

const getCategorySearchPriority = (category, searchLower) => {
  const idValue = (category.id || '').toLowerCase()
  const nameValue = (category.name || '').toLowerCase()

  if (idValue === searchLower) {
    return 0
  }

  if (idValue.startsWith(`${searchLower}-`)) {
    return 1
  }

  if (idValue.startsWith(searchLower)) {
    return 2
  }

  if (nameValue.startsWith(searchLower)) {
    return 3
  }

  if (idValue.includes(searchLower)) {
    return 4
  }

  return 5
}

const walkCategoryTree = (nodes, visitor) => {
  for (const node of nodes || []) {
    visitor(node)
    walkCategoryTree(node.children || [], visitor)
  }
}

const flattenAllCategoryNodes = (roots) => {
  const acc = []
  walkCategoryTree(roots, (n) => acc.push(n))
  return acc
}

const buildCategoryParentIdMap = (roots, map = new Map(), parentId = null) => {
  for (const node of roots || []) {
    map.set(node.id, parentId)
    buildCategoryParentIdMap(node.children || [], map, node.id)
  }
  return map
}

const getCategoryDepthFromParentMap = (categoryId, parentByChildId) => {
  let depth = 0
  let cur = parentByChildId.get(categoryId)
  while (cur != null) {
    depth += 1
    cur = parentByChildId.get(cur)
  }
  return depth
}

const countCategoryMetafieldKeys = (category) => normalizeCategoryMetafieldIds(category?.metafields).length

/** Visual hierarchy for Settings → Categories tree rows (depth 0 = root). */
const getCategoryTreeDepthPresentation = (depth) => {
  const idGutterRem = depth * 0.7
  const nameIndentRem = 0.65 + depth * 2.35
  if (depth <= 0) {
    return {
      rowStyle: { backgroundColor: 'rgba(var(--bs-secondary-rgb), 0.04)' },
      idCellStyle: { paddingLeft: `${idGutterRem}rem` },
      nameCellStyle: { paddingLeft: `${nameIndentRem}rem` },
    }
  }
  const alpha = Math.min(0.09 + (depth - 1) * 0.055, 0.32)
  const barPx = Math.min(5 + (depth - 1) * 4, 18)
  const accentRgbVar = depth % 2 === 1 ? '--bs-primary-rgb' : '--bs-info-rgb'
  return {
    rowStyle: {
      backgroundColor: `rgba(var(${accentRgbVar}), ${alpha})`,
      boxShadow: `inset ${barPx}px 0 0 rgba(var(${accentRgbVar}), 0.55)`,
    },
    idCellStyle: { paddingLeft: `${idGutterRem}rem` },
    nameCellStyle: { paddingLeft: `${nameIndentRem}rem` },
  }
}

function Settings() {
  const { settings, preferences, updateSettings, updatePreferences, isLoading, initializeFromServer } = useSettings()
  const { showToast } = useApp()
  const { hasPermission } = useAuth()
  const isSuperAdmin = hasPermission('super_admin')
  
  const [formData, setFormData] = useState({
    general: {
      language: 'en',
      cameraIp: '',
    },
    display: {
      theme: 'light',
      itemsPerPage: 25,
    },
    system: {
      sessionTimeout: 120,
    },
  })
  const [saving, setSaving] = useState(false)
  const [supportedLanguages, setSupportedLanguages] = useState([])
  const [languageNames, setLanguageNames] = useState({})

  const [categories, setCategories] = useState([])
  const [filteredCategories, setFilteredCategories] = useState([])
  const [categoriesLoading, setCategoriesLoading] = useState(false)
  const [categorySearchTerm, setCategorySearchTerm] = useState('')
  const [expandedCategories, setExpandedCategories] = useState(new Set())
  const [expandedTreeNodes, setExpandedTreeNodes] = useState(new Set())
  const [sortField, setSortField] = useState(null) // 'metafieldsCount' or null
  const [sortDirection, setSortDirection] = useState('asc') // 'asc' or 'desc'
  const [globalMetafields, setGlobalMetafields] = useState([])
  const [metafieldsTabLoaded, setMetafieldsTabLoaded] = useState(false)

  const metafieldsById = useMemo(
    () => Object.fromEntries((globalMetafields || []).map((m) => [m.id, m])),
    [globalMetafields]
  )

  const loadGlobalMetafields = async () => {
    try {
      const res = await apiClient.getMetafields()
      setGlobalMetafields(res.metafields || [])
    } catch (error) {
      console.error('Failed to load metafield definitions:', error)
      showToast(error.message || 'Failed to load metafield definitions', 'error')
    }
  }

  useEffect(() => {
    // Backend returns theme at root level (preferences.theme) or nested (preferences.display.theme)
    const theme = preferences?.theme || preferences?.display?.theme || settings?.display?.theme || 'light'
    const htmlElement = document.documentElement
    
    if (theme === 'dark') {
      htmlElement.setAttribute('data-bs-theme', 'dark')
    } else if (theme === 'auto') {
      const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches
      htmlElement.setAttribute('data-bs-theme', prefersDark ? 'dark' : 'light')
    } else {
      htmlElement.setAttribute('data-bs-theme', 'light')
    }
  }, [preferences?.theme, preferences?.display?.theme, settings?.display?.theme])

  useEffect(() => {
    const loadSupportedLanguages = async () => {
      try {
        const response = await apiClient.getSupportedLanguages()
        if (response?.languages) {
          setSupportedLanguages(response.languages)
          setLanguageNames(response.language_names || {})
        }
      } catch (error) {
        console.error('Failed to load supported languages:', error)
      }
    }
    loadSupportedLanguages()
  }, [])

  useEffect(() => {
    if (settings || preferences) {
      // Backend returns preferences with itemsPerPage at root level
      const itemsPerPage = preferences?.itemsPerPage || settings?.display?.itemsPerPage || 25
      
      setFormData({
        general: {
          language: settings?.general?.language || preferences?.language || 'en',
          cameraIp: typeof settings?.general?.cameraIp === 'string' ? settings.general.cameraIp : '',
        },
        display: {
          theme: preferences?.theme || settings?.display?.theme || 'light',
          itemsPerPage: itemsPerPage,
        },
        system: {
          sessionTimeout: settings?.system?.sessionTimeout || 120,
        },
      })
    }
  }, [settings, preferences])

  const handleGeneralSubmit = async (e) => {
    e.preventDefault()
    try {
      setSaving(true)
      const previousLanguage = settings?.general?.language || preferences?.language || 'en'
      const languageChanged = formData.general.language !== previousLanguage

      try {
        await apiClient.updateSettings({
          general: formData.general,
        })
        await initializeFromServer()
      } catch (error) {
        console.error('Failed to update settings:', error)
        showToast(error.message || 'Failed to update general settings', 'error')
        return
      }

      if (languageChanged) {
        const preservedPreferences = {
          theme: preferences?.theme || preferences?.display?.theme || settings?.display?.theme || 'light',
          itemsPerPage: preferences?.itemsPerPage || preferences?.display?.itemsPerPage || settings?.display?.itemsPerPage || 25,
          showImages: preferences?.showImages !== undefined ? preferences.showImages : true,
        }
        localStorage.setItem('preservedPreferences', JSON.stringify(preservedPreferences))
        try {
          await apiClient.changeLanguage(formData.general.language)
          showToast('Language changed successfully. Reloading page...', 'success')
          setTimeout(() => {
            window.location.reload()
          }, 1500)
        } catch (error) {
          console.error('Failed to change language:', error)
          showToast('General settings saved, but language sync failed. Please refresh manually.', 'warning')
        }
      } else {
        showToast('General settings saved successfully', 'success')
      }
    } catch (error) {
      // Error already handled in context
    } finally {
      setSaving(false)
    }
  }

  const handleDisplaySubmit = async (e) => {
    e.preventDefault()
    try {
      setSaving(true)
      // Backend expects preferences with theme at root level, not nested
      await updatePreferences({
        language: preferences?.language || settings?.general?.language || 'en',
        theme: formData.display.theme,
        itemsPerPage: formData.display.itemsPerPage,
        showImages: preferences?.showImages !== undefined ? preferences.showImages : true,
      })
      // Ensure theme is applied immediately after save
      const theme = formData.display.theme
      if (theme) {
        const htmlElement = document.documentElement
        if (theme === 'dark') {
          htmlElement.setAttribute('data-bs-theme', 'dark')
        } else if (theme === 'auto') {
          const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches
          htmlElement.setAttribute('data-bs-theme', prefersDark ? 'dark' : 'light')
        } else {
          htmlElement.setAttribute('data-bs-theme', 'light')
        }
      }
      // Don't show toast here - SettingsContext already shows it
    } catch (error) {
      // Error already handled in context
    } finally {
      setSaving(false)
    }
  }

  const handleSystemSubmit = async (e) => {
    e.preventDefault()
    if (!isSuperAdmin) {
      showToast('Only administrators can modify system settings', 'error')
      return
    }
    try {
      setSaving(true)
      await updateSettings({
        system: formData.system,
      })
      showToast('System settings updated successfully', 'success')
    } catch (error) {
      // Error already handled in context
    } finally {
      setSaving(false)
    }
  }

  const handleExportSettings = () => {
    const exportData = {
      settings,
      preferences,
      exportedAt: new Date().toISOString(),
    }
    const blob = new Blob([JSON.stringify(exportData, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `settings-${new Date().toISOString().split('T')[0]}.json`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
    showToast('Settings exported successfully', 'success')
  }

  const handleResetAllSettings = () => {
    if (!window.confirm('Are you sure you want to reset all settings to their default values? This action cannot be undone.')) {
      return
    }
    setFormData({
      general: { language: 'en', cameraIp: '' },
      display: { theme: 'light', itemsPerPage: 25 },
      system: { sessionTimeout: 120 },
    })
    showToast('Settings reset to defaults. Please save to apply changes.', 'info')
  }

  const loadCategories = async () => {
    try {
      setCategoriesLoading(true)
      const response = await apiClient.getCategoryManagementCategories()
      if (response && response.categories) {
        setCategories(response.categories)
      } else {
        setCategories([])
      }
    } catch (error) {
      console.error('Failed to load categories:', error)
      showToast(error.message || 'Failed to load categories', 'error')
      setCategories([])
    } finally {
      setCategoriesLoading(false)
    }
  }

  // Load categories when Categories tab is accessed (lazy loading)
  const [categoriesTabLoaded, setCategoriesTabLoaded] = useState(false)
  const [externalAccessTabLoaded, setExternalAccessTabLoaded] = useState(false)
  
  useEffect(() => {
    if (categoriesTabLoaded) {
      loadCategories()
      loadGlobalMetafields()
    }
  }, [categoriesTabLoaded])

  useEffect(() => {
    if (metafieldsTabLoaded) {
      loadGlobalMetafields()
    }
  }, [metafieldsTabLoaded])

  // Filter and sort categories (API returns a tree under `children`; rows are { node, depth, hasChildren })
  useEffect(() => {
    const searchTrim = categorySearchTerm.trim()
    const searchLower = searchTrim.toLowerCase()
    const parentByChildId = buildCategoryParentIdMap(categories)

    const metafieldsCountSort = (rowA, rowB) => {
      const countA = countCategoryMetafieldKeys(rowA.node)
      const countB = countCategoryMetafieldKeys(rowB.node)

      if (sortDirection === 'asc') {
        const countDiff = countA - countB
        return countDiff !== 0 ? countDiff : compareCategoryDisplayOrder(rowA.node, rowB.node)
      }

      const countDiff = countB - countA
      return countDiff !== 0 ? countDiff : compareCategoryDisplayOrder(rowA.node, rowB.node)
    }

    let rows = []

    if (sortField === 'metafieldsCount') {
      rows = flattenAllCategoryNodes(categories).map((node) => ({
        node,
        depth: getCategoryDepthFromParentMap(node.id, parentByChildId),
        hasChildren: (node.children || []).length > 0,
      }))
      rows.sort(metafieldsCountSort)
      if (searchTrim) {
        rows = rows.filter(
          (r) =>
            r.node.name?.toLowerCase().includes(searchLower) ||
            r.node.id?.toLowerCase().includes(searchLower)
        )
      }
    } else if (searchTrim) {
      const matched = flattenAllCategoryNodes(categories).filter(
        (cat) =>
          cat.name?.toLowerCase().includes(searchLower) ||
          cat.id?.toLowerCase().includes(searchLower)
      )
      matched.sort((a, b) => {
        const priorityDiff =
          getCategorySearchPriority(a, searchLower) - getCategorySearchPriority(b, searchLower)
        if (priorityDiff !== 0) {
          return priorityDiff
        }
        return compareCategoryDisplayOrder(a, b)
      })
      rows = matched.map((node) => ({
        node,
        depth: getCategoryDepthFromParentMap(node.id, parentByChildId),
        hasChildren: (node.children || []).length > 0,
      }))
    } else {
      // Show every category (flat, indented by depth) so none stay hidden in a
      // collapsed tree branch.
      rows = flattenAllCategoryNodes(categories).map((node) => ({
        node,
        depth: getCategoryDepthFromParentMap(node.id, parentByChildId),
        hasChildren: (node.children || []).length > 0,
      }))
    }

    // Guard against duplicate category ids (duplicate Firestore docs): repeated
    // React keys would misplace the expanded metafields panel and repeat rows.
    const seenRowIds = new Set()
    const uniqueRows = rows.filter((row) => {
      if (seenRowIds.has(row.node.id)) {
        return false
      }
      seenRowIds.add(row.node.id)
      return true
    })

    setFilteredCategories(uniqueRows)
  }, [
    categorySearchTerm,
    categories,
    sortField,
    sortDirection,
    expandedTreeNodes,
  ])

  const handleSort = (field) => {
    if (sortField === field) {
      setSortDirection(prev => prev === 'asc' ? 'desc' : 'asc')
    } else {
      setSortField(field)
      setSortDirection('asc')
    }
  }

  const toggleCategoryExpansion = (categoryId) => {
    setExpandedCategories((prev) => {
      const newSet = new Set(prev)
      if (newSet.has(categoryId)) {
        newSet.delete(categoryId)
      } else {
        newSet.add(categoryId)
      }
      return newSet
    })
  }

  const toggleCategoryTreeExpansion = (categoryId, event) => {
    event?.stopPropagation()
    setExpandedTreeNodes((prev) => {
      const next = new Set(prev)
      if (next.has(categoryId)) {
        next.delete(categoryId)
      } else {
        next.add(categoryId)
      }
      return next
    })
  }

  const handleRemoveCategoryMetafield = async (category, metafieldKey) => {
    const label = metafieldsById[metafieldKey]?.name || metafieldKey
    if (!window.confirm(`Remove metafield "${label}" from category ${category.id}?`)) {
      return
    }
    try {
      const nextIds = normalizeCategoryMetafieldIds(category.metafields).filter((id) => id !== metafieldKey)
      await apiClient.updateCategory(category.id, {
        id: category.id,
        metafields: nextIds,
      })
      showToast(`Removed ${label} from ${category.id}`, 'success')
      await loadCategories()
    } catch (error) {
      console.error('Failed to remove category metafield:', error)
      showToast(error.message || 'Failed to remove metafield from category', 'error')
    }
  }

  if (isLoading) {
    return (
      <Container fluid className="mt-3">
        <div className="text-center py-5">
          <div className="spinner-border text-primary" role="status">
            <span className="visually-hidden">Loading...</span>
          </div>
        </div>
      </Container>
    )
  }

  return (
    <Container fluid className="mt-3">
      <Row>
        <Col xs={12}>
          <Card>
            <Card.Header>
              <h2 className="mb-0">
                <i className="bi bi-gear me-2"></i>
                Settings
              </h2>
              <p className="text-muted mb-0 mt-2">Configure application preferences and system settings</p>
            </Card.Header>
            <Card.Body>
              <Tabs 
                defaultActiveKey="general" 
                id="settings-tabs"
                onSelect={(key) => {
                  if (key === 'categories' && !categoriesTabLoaded) {
                    setCategoriesTabLoaded(true)
                  }
                  if (key === 'metafields' && !metafieldsTabLoaded) {
                    setMetafieldsTabLoaded(true)
                  }
                  if (key === 'external-access' && !externalAccessTabLoaded) {
                    setExternalAccessTabLoaded(true)
                  }
                }}
              >
                <Tab eventKey="general" title="General">
                  <Form onSubmit={handleGeneralSubmit}>
                    <Row>
                      <Col md={6}>
                        <Form.Group className="mb-3">
                          <Form.Label>Language</Form.Label>
                          <Form.Select
                            value={formData.general.language}
                            onChange={(e) =>
                              setFormData({
                                ...formData,
                                general: { ...formData.general, language: e.target.value },
                              })
                            }
                          >
                            {supportedLanguages.length > 0 ? (
                              supportedLanguages.map((lang) => (
                                <option key={lang} value={lang}>
                                  {languageNames[lang] || lang}
                                </option>
                              ))
                            ) : (
                              <option value="en">English</option>
                            )}
                          </Form.Select>
                          <Form.Text className="text-muted">
                            Changing language will reload the page
                          </Form.Text>
                        </Form.Group>
                      </Col>
                      <Col md={6}>
                        <Form.Group className="mb-3">
                          <Form.Label>Camera IP</Form.Label>
                          <Form.Control
                            type="text"
                            placeholder="e.g. 192.168.1.100"
                            autoComplete="off"
                            value={formData.general.cameraIp}
                            onChange={(e) =>
                              setFormData({
                                ...formData,
                                general: { ...formData.general, cameraIp: e.target.value },
                              })
                            }
                          />
                          <Form.Text className="text-muted">
                            Default address for IP camera mode when taking logistics photos (MJPEG at /video).
                          </Form.Text>
                        </Form.Group>
                      </Col>
                    </Row>
                    <div className="d-flex gap-2">
                      <Button variant="primary" type="submit" disabled={saving}>
                        <i className="bi bi-check-circle me-1"></i>
                        {saving ? 'Saving...' : 'Save General Settings'}
                      </Button>
                      <Button
                        variant="outline-secondary"
                        type="button"
                        onClick={() =>
                          setFormData({
                            ...formData,
                            general: { language: 'en', cameraIp: '' },
                          })
                        }
                      >
                        <i className="bi bi-arrow-clockwise me-1"></i>
                        Reset
                      </Button>
                    </div>
                  </Form>
                </Tab>

                <Tab eventKey="categories" title="Categories">
                  <div className="mb-3">
                    <Row>
                      <Col md={4}>
                        <Form.Control
                          type="text"
                          placeholder="Search categories..."
                          value={categorySearchTerm}
                          onChange={(e) => setCategorySearchTerm(e.target.value)}
                        />
                      </Col>
                      <Col md={8} className="d-flex justify-content-end align-items-center flex-wrap gap-2">
                        <Button
                          variant="outline-primary" 
                          onClick={loadCategories}
                          disabled={categoriesLoading}
                        >
                          <i className="bi bi-arrow-clockwise me-1"></i>
                          {categoriesLoading ? 'Loading...' : 'Refresh'}
                        </Button>
                      </Col>
                    </Row>
                  </div>

                  {categoriesLoading ? (
                    <div className="text-center py-5">
                      <div className="spinner-border text-primary" role="status">
                        <span className="visually-hidden">Loading...</span>
                      </div>
                    </div>
                  ) : (
                    <>
                      <div className="table-responsive">
                        <Table hover className="mb-0">
                          <thead>
                            <tr>
                              <th>ID</th>
                              <th>Name</th>
                              <th 
                                style={{ cursor: 'pointer' }}
                                onClick={() => handleSort('metafieldsCount')}
                              >
                                Metafields Count
                                {sortField === 'metafieldsCount' && (
                                  <i className={`bi bi-arrow-${sortDirection === 'asc' ? 'up' : 'down'} ms-1`}></i>
                                )}
                              </th>
                            </tr>
                          </thead>
                          <tbody>
                            {filteredCategories.length === 0 ? (
                              <tr>
                                <td colSpan="3" className="text-center py-4">
                                  <p className="text-muted mb-0">
                                    {categorySearchTerm ? 'No categories found matching your search' : 'No categories found. Click Refresh to load categories.'}
                                  </p>
                                </td>
                              </tr>
                            ) : (
                              filteredCategories.map((row) => {
                                const category = row.node
                                const { depth, hasChildren } = row
                                const isExpanded = expandedCategories.has(category.id)
                                const metafields = normalizeCategoryMetafields(
                                  category.metafields || {},
                                  metafieldsById
                                )
                                const metafieldsCount = Object.keys(metafields).length
                                const showCategoryTreeControls = false
                                const isTreeBranchExpanded =
                                  hasChildren && expandedTreeNodes.has(category.id)
                                const nameOpensTree = showCategoryTreeControls && hasChildren
                                const treePresent = getCategoryTreeDepthPresentation(depth)

                                return (
                                  <React.Fragment key={category.id}>
                                    <tr style={treePresent.rowStyle}>
                                      <td
                                        className="align-middle"
                                        style={{
                                          cursor: 'pointer',
                                          width: '1%',
                                          ...treePresent.idCellStyle,
                                        }}
                                        onClick={() => toggleCategoryExpansion(category.id)}
                                        title={isExpanded ? 'Hide metafields' : 'Show metafields'}
                                      >
                                        <code className="text-primary user-select-none">
                                          <i
                                            className={`bi bi-chevron-${isExpanded ? 'down' : 'right'} me-1`}
                                            aria-hidden
                                          />
                                          {category.id}
                                        </code>
                                      </td>
                                      <td
                                        className="align-middle"
                                        style={{
                                          ...treePresent.nameCellStyle,
                                          cursor: nameOpensTree ? 'pointer' : 'default',
                                        }}
                                        title={
                                          nameOpensTree
                                            ? isTreeBranchExpanded
                                              ? 'Collapse subcategories'
                                              : 'Expand subcategories'
                                            : undefined
                                        }
                                        role={nameOpensTree ? 'button' : undefined}
                                        tabIndex={nameOpensTree ? 0 : undefined}
                                        onClick={() => {
                                          if (!nameOpensTree) {
                                            return
                                          }
                                          toggleCategoryTreeExpansion(category.id)
                                        }}
                                        onKeyDown={(e) => {
                                          if (!nameOpensTree) {
                                            return
                                          }
                                          if (e.key === 'Enter' || e.key === ' ') {
                                            e.preventDefault()
                                            toggleCategoryTreeExpansion(category.id)
                                          }
                                        }}
                                      >
                                        {nameOpensTree ? (
                                          <span className="text-secondary me-1" aria-hidden>
                                            <i
                                              className={`bi bi-chevron-${isTreeBranchExpanded ? 'down' : 'right'}`}
                                            />
                                          </span>
                                        ) : null}
                                        {category.name}
                                      </td>
                                      <td className="align-middle">
                                        {metafieldsCount}
                                      </td>
                                    </tr>
                                    {isExpanded && (
                                      <tr style={treePresent.rowStyle}>
                                        <td colSpan="3" className="p-0">
                                          <div
                                            className={`p-3 border-top ${
                                              depth > 0 ? 'bg-body-secondary' : 'bg-light'
                                            }`}
                                            style={{
                                              marginLeft: `${depth * 0.7}rem`,
                                              borderLeft:
                                                depth > 0
                                                  ? '2px dashed rgba(var(--bs-primary-rgb), 0.35)'
                                                  : undefined,
                                            }}
                                          >
                                            <div className="mb-3">
                                              <h6 className="mb-2">Metafields</h6>
                                              <div className="text-muted small">{category.name}</div>
                                            </div>
                                            
                                            {metafieldsCount === 0 ? (
                                              <div className="text-muted text-center py-2 mb-3">
                                                <i className="bi bi-tags"></i>
                                                <p className="mb-0">No metafields configured for this category</p>
                                              </div>
                                            ) : (
                                              <div className="border rounded p-3 mb-3 bg-white">
                                                {Object.entries(metafields).map(([key, value]) => {
                                                  const definition = normalizeCategoryMetafieldDefinition(value)
                                                  return (
                                                  <div key={key} className="d-flex justify-content-between align-items-center mb-2 p-2 border rounded">
                                                    <div className="flex-grow-1">
                                                      <div>
                                                        <strong>
                                                          {metafieldsById[key]?.name || formatMetafieldLabel(key)}
                                                        </strong>
                                                        <code className="text-muted small ms-2">{key}</code>
                                                      </div>
                                                      <div className="text-muted small">
                                                        Type: {getMetafieldTypeLabel(definition.shopify_type, definition)}
                                                      </div>
                                                      {metafieldTypeSupportsChoices(definition.shopify_type) && (
                                                        <div className="text-muted small">
                                                          Options: {definition.value_options.length > 0 ? definition.value_options.join(', ') : '(empty)'}
                                                        </div>
                                                      )}
                                                    </div>
                                                    <Button
                                                      variant="outline-danger"
                                                      size="sm"
                                                      onClick={() => handleRemoveCategoryMetafield(category, key)}
                                                    >
                                                      <i className="bi bi-trash me-1"></i>
                                                      Remove
                                                    </Button>
                                                  </div>
                                                )})}
                                              </div>
                                            )}
                                          </div>
                                        </td>
                                      </tr>
                                    )}
                                  </React.Fragment>
                                )
                              })
                            )}
                          </tbody>
                        </Table>
                      </div>
                    </>
                  )}
                </Tab>

                <Tab eventKey="metafields" title="Metafields">
                  <MetafieldsSettingsTab
                    isActive={metafieldsTabLoaded}
                    onRegistryUpdated={loadGlobalMetafields}
                  />
                </Tab>

                <Tab eventKey="display" title="Display">
                  <Form onSubmit={handleDisplaySubmit}>
                    <Row>
                      <Col md={6}>
                        <Form.Group className="mb-3">
                          <Form.Label>Theme</Form.Label>
                          <Form.Select
                            value={formData.display.theme}
                            onChange={(e) => {
                              const newTheme = e.target.value
                              setFormData({
                                ...formData,
                                display: { ...formData.display, theme: newTheme },
                              })
                              // Apply immediately
                              const htmlElement = document.documentElement
                              if (newTheme === 'dark') {
                                htmlElement.setAttribute('data-bs-theme', 'dark')
                              } else if (newTheme === 'auto') {
                                const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches
                                htmlElement.setAttribute('data-bs-theme', prefersDark ? 'dark' : 'light')
                              } else {
                                htmlElement.setAttribute('data-bs-theme', 'light')
                              }
                            }}
                          >
                            <option value="light">Light</option>
                            <option value="dark">Dark</option>
                            <option value="auto">Auto (System)</option>
                          </Form.Select>
                        </Form.Group>
                      </Col>
                      <Col md={6}>
                        <Form.Group className="mb-3">
                          <Form.Label>Items per Page</Form.Label>
                          <Form.Select
                            value={formData.display.itemsPerPage}
                            onChange={(e) =>
                              setFormData({
                                ...formData,
                                display: {
                                  ...formData.display,
                                  itemsPerPage: parseInt(e.target.value) || 25,
                                },
                              })
                            }
                          >
                            <option value="10">10</option>
                            <option value="25">25</option>
                            <option value="50">50</option>
                            <option value="100">100</option>
                          </Form.Select>
                        </Form.Group>
                      </Col>
                    </Row>

                    <div className="d-flex gap-2">
                      <Button variant="primary" type="submit" disabled={saving}>
                        <i className="bi bi-check-circle me-1"></i>
                        {saving ? 'Saving...' : 'Save Display Settings'}
                      </Button>
                      <Button
                        variant="outline-secondary"
                        type="button"
                        onClick={() =>
                          setFormData({
                            ...formData,
                            display: { theme: 'light', itemsPerPage: 25 },
                          })
                        }
                      >
                        <i className="bi bi-arrow-clockwise me-1"></i>
                        Reset
                      </Button>
                    </div>
                  </Form>
                </Tab>

                {isSuperAdmin && (
                  <Tab eventKey="external-access" title="External Access">
                    {externalAccessTabLoaded ? (
                      <ExternalAccessSettings />
                    ) : (
                      <div className="py-3 text-muted">
                        Open this tab to manage external access API keys.
                      </div>
                    )}
                  </Tab>
                )}

                {isSuperAdmin && (
                  <Tab eventKey="system" title="System">
                    <Form onSubmit={handleSystemSubmit}>
                      <Row>
                        <Col md={6}>
                          <Form.Group className="mb-3">
                            <Form.Label>Session Timeout (minutes)</Form.Label>
                            <Form.Control
                              type="number"
                              min="15"
                              max="480"
                              value={formData.system.sessionTimeout}
                              onChange={(e) =>
                                setFormData({
                                  ...formData,
                                  system: {
                                    ...formData.system,
                                    sessionTimeout: parseInt(e.target.value) || 120,
                                  },
                                })
                              }
                            />
                          </Form.Group>
                        </Col>
                      </Row>

                      <div className="d-flex gap-2">
                        <Button variant="primary" type="submit" disabled={saving}>
                          <i className="bi bi-check-circle me-1"></i>
                          {saving ? 'Saving...' : 'Save System Settings'}
                        </Button>
                        <Button
                          variant="outline-secondary"
                          type="button"
                          onClick={() =>
                            setFormData({
                              ...formData,
                              system: { sessionTimeout: 120 },
                            })
                          }
                        >
                          <i className="bi bi-arrow-clockwise me-1"></i>
                          Reset
                        </Button>
                      </div>
                    </Form>
                  </Tab>
                )}

                <Tab eventKey="actions" title="Actions">
                  <Row>
                    <Col md={6}>
                      <Card>
                        <Card.Header>
                          <h5 className="card-title mb-0">
                            <i className="bi bi-download me-1"></i>
                            Export Settings
                          </h5>
                        </Card.Header>
                        <Card.Body>
                          <p className="card-text">
                            Export your current settings to a JSON file for backup or migration.
                          </p>
                          <Button variant="primary" onClick={handleExportSettings}>
                            <i className="bi bi-download me-1"></i>
                            Export Settings
                          </Button>
                        </Card.Body>
                      </Card>
                    </Col>
                    <Col md={6}>
                      <Card>
                        <Card.Header>
                          <h5 className="card-title mb-0">
                            <i className="bi bi-arrow-clockwise me-1"></i>
                            Reset All Settings
                          </h5>
                        </Card.Header>
                        <Card.Body>
                          <p className="card-text">
                            Reset all your settings to their default values. This action cannot be undone.
                          </p>
                          <Button variant="warning" onClick={handleResetAllSettings}>
                            <i className="bi bi-arrow-clockwise me-1"></i>
                            Reset All Settings
                          </Button>
                        </Card.Body>
                      </Card>
                    </Col>
                  </Row>
                </Tab>
              </Tabs>
            </Card.Body>
          </Card>
        </Col>
      </Row>

    </Container>
  )
}

export default Settings
