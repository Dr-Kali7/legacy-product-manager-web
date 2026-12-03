import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import {
  DEFAULT_METAFIELD_PICK,
  METAFIELD_PICK_BY_ID_LIST,
  METAFIELD_PICK_BY_ID_ONE,
  SHOPIFY_ADMIN_METAFIELD_MENU_LIST,
  SHOPIFY_ADMIN_METAFIELD_MENU_ONE,
  getMetafieldLabelForPick,
} from '../../utils/metafieldTypes'

const SHELL_BG = '#20252c'
const SHELL_BORDER = 'rgba(255, 255, 255, 0.12)'
const TEXT = '#f8f9fa'
const MUTED = 'rgba(255, 255, 255, 0.55)'
const MENU_BG = '#2a3038'
const MENU_BORDER = 'rgba(255, 255, 255, 0.1)'
const VIEWPORT_PAD = 8
const MENU_GAP = 6
const TYPE_MENU_MIN_COMFORT = 200
const MODE_MENU_ESTIMATE = 130
/** Above table rows, Bootstrap dropdowns (1000), modals (1055) */
const MENU_LAYER_Z = 10800

function computeMenuPlacement(rect, options) {
  const { modeMenu } = options
  const vh = window.innerHeight
  const spaceBelow = vh - rect.bottom - VIEWPORT_PAD
  const spaceAbove = rect.top - VIEWPORT_PAD
  const defaultTypeMax = Math.min(380, vh * 0.65)

  if (modeMenu) {
    const need = MODE_MENU_ESTIMATE + MENU_GAP
    const openUp = spaceBelow < need && spaceAbove > spaceBelow
    return { openUp }
  }

  const openUp = spaceBelow < TYPE_MENU_MIN_COMFORT && spaceAbove > spaceBelow
  const avail = (openUp ? spaceAbove : spaceBelow) - MENU_GAP
  const maxHeight = Math.max(100, Math.min(defaultTypeMax, Math.max(0, avail)))
  return { openUp, maxHeight }
}

function filterAdminMenu(menu, query) {
  const q = String(query || '').trim().toLowerCase()
  if (!q) {
    return menu
  }
  return menu
    .map(({ group, items }) => ({
      group,
      items: items.filter((it) => it.label.toLowerCase().includes(q)),
    }))
    .filter((g) => g.items.length > 0)
}

function ShopifyMetafieldTypePicker({ pickState, onPickChange }) {
  const state = pickState && typeof pickState === 'object' ? pickState : DEFAULT_METAFIELD_PICK
  const mode = state.mode === 'list' ? 'list' : 'one'
  const pickId = state.pickId || DEFAULT_METAFIELD_PICK.pickId

  const wrapperRef = useRef(null)
  const shellRef = useRef(null)
  const typeMenuPortalRef = useRef(null)
  const modeMenuPortalRef = useRef(null)
  const searchInputRef = useRef(null)
  const [modeMenuOpen, setModeMenuOpen] = useState(false)
  const [typeMenuOpen, setTypeMenuOpen] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [typeMenuFixedStyle, setTypeMenuFixedStyle] = useState(null)
  const [modeMenuFixedStyle, setModeMenuFixedStyle] = useState(null)

  const menuSource = mode === 'list' ? SHOPIFY_ADMIN_METAFIELD_MENU_LIST : SHOPIFY_ADMIN_METAFIELD_MENU_ONE
  const filteredMenu = useMemo(() => filterAdminMenu(menuSource, searchQuery), [menuSource, searchQuery])

  const registry = mode === 'list' ? METAFIELD_PICK_BY_ID_LIST : METAFIELD_PICK_BY_ID_ONE
  const activePickId = registry[pickId] ? pickId : (mode === 'list' ? 'list-rec-single' : 'one-rec-single')
  const displayLabel = getMetafieldLabelForPick({ mode, pickId: activePickId })

  useEffect(() => {
    const handleClickOutside = (event) => {
      const t = event.target
      if (wrapperRef.current?.contains(t)) {
        return
      }
      if (typeMenuPortalRef.current?.contains(t)) {
        return
      }
      if (modeMenuPortalRef.current?.contains(t)) {
        return
      }
      setModeMenuOpen(false)
      setTypeMenuOpen(false)
      setSearchQuery('')
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  useEffect(() => {
    if (typeMenuOpen && searchInputRef.current) {
      searchInputRef.current.focus()
    }
    if (!typeMenuOpen) {
      setSearchQuery('')
      setTypeMenuFixedStyle(null)
    }
  }, [typeMenuOpen])

  useEffect(() => {
    if (!modeMenuOpen) {
      setModeMenuFixedStyle(null)
    }
  }, [modeMenuOpen])

  const updateTypeMenuPlacement = () => {
    const el = shellRef.current
    if (!el || !typeMenuOpen) {
      setTypeMenuFixedStyle(null)
      return
    }
    const rect = el.getBoundingClientRect()
    const vh = window.innerHeight
    const spaceBelow = vh - rect.bottom - VIEWPORT_PAD - MENU_GAP
    const spaceAbove = rect.top - VIEWPORT_PAD - MENU_GAP
    const cap = Math.min(380, vh * 0.65)

    let { openUp, maxHeight } = computeMenuPlacement(rect, { modeMenu: false })

    const menuEl = typeMenuPortalRef.current
    if (menuEl) {
      const br = menuEl.getBoundingClientRect()
      if (!openUp && br.bottom > vh - VIEWPORT_PAD && spaceAbove > spaceBelow) {
        openUp = true
      }
      if (openUp && br.top < VIEWPORT_PAD) {
        openUp = true
      }
      maxHeight = Math.max(100, Math.min(cap, openUp ? spaceAbove : spaceBelow))
    }

    const H = window.innerHeight
    if (openUp) {
      setTypeMenuFixedStyle({
        position: 'fixed',
        left: rect.left,
        width: rect.width,
        maxHeight,
        top: 'auto',
        bottom: H - rect.top + MENU_GAP,
        zIndex: MENU_LAYER_Z,
      })
    } else {
      setTypeMenuFixedStyle({
        position: 'fixed',
        left: rect.left,
        width: rect.width,
        maxHeight,
        top: rect.bottom + MENU_GAP,
        bottom: 'auto',
        zIndex: MENU_LAYER_Z,
      })
    }
  }

  const updateModeMenuPlacement = () => {
    const el = shellRef.current
    if (!el || !modeMenuOpen) {
      setModeMenuFixedStyle(null)
      return
    }
    const rect = el.getBoundingClientRect()
    const H = window.innerHeight
    const { openUp } = computeMenuPlacement(rect, { modeMenu: true })
    if (openUp) {
      setModeMenuFixedStyle({
        position: 'fixed',
        left: rect.left,
        minWidth: '220px',
        width: 'max-content',
        top: 'auto',
        bottom: H - rect.top + MENU_GAP,
        zIndex: MENU_LAYER_Z,
      })
    } else {
      setModeMenuFixedStyle({
        position: 'fixed',
        left: rect.left,
        minWidth: '220px',
        width: 'max-content',
        top: rect.bottom + MENU_GAP,
        bottom: 'auto',
        zIndex: MENU_LAYER_Z,
      })
    }
  }

  useLayoutEffect(() => {
    if (!typeMenuOpen) {
      return undefined
    }
    updateTypeMenuPlacement()
    const raf = requestAnimationFrame(updateTypeMenuPlacement)
    const onReposition = () => {
      updateTypeMenuPlacement()
    }
    window.addEventListener('scroll', onReposition, true)
    window.addEventListener('resize', onReposition)
    return () => {
      cancelAnimationFrame(raf)
      window.removeEventListener('scroll', onReposition, true)
      window.removeEventListener('resize', onReposition)
    }
  }, [typeMenuOpen, filteredMenu, searchQuery, mode])

  useLayoutEffect(() => {
    if (!modeMenuOpen) {
      return undefined
    }
    updateModeMenuPlacement()
    const raf = requestAnimationFrame(updateModeMenuPlacement)
    const onReposition = () => updateModeMenuPlacement()
    window.addEventListener('scroll', onReposition, true)
    window.addEventListener('resize', onReposition)
    return () => {
      cancelAnimationFrame(raf)
      window.removeEventListener('scroll', onReposition, true)
      window.removeEventListener('resize', onReposition)
    }
  }, [modeMenuOpen])

  const shellStyle = {
    display: 'flex',
    alignItems: 'stretch',
    width: '100%',
    minHeight: '36px',
    borderRadius: '10px',
    border: `1px solid ${SHELL_BORDER}`,
    background: SHELL_BG,
    overflow: 'visible',
  }

  const modeTriggerStyle = {
    border: 0,
    background: 'transparent',
    color: TEXT,
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    padding: '0 10px 0 12px',
    flexShrink: 0,
    borderRight: `1px solid ${SHELL_BORDER}`,
  }

  const pillStyle = {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '4px',
    height: '28px',
    padding: '0 10px',
    borderRadius: '999px',
    background: 'rgba(255,255,255,0.12)',
    border: `1px solid ${SHELL_BORDER}`,
    color: TEXT,
    fontWeight: 700,
    fontSize: '0.8125rem',
  }

  const typeTriggerStyle = {
    border: 0,
    background: 'transparent',
    color: TEXT,
    flex: 1,
    minWidth: 0,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: '0 12px',
    gap: '8px',
  }

  const setMode = (nextMode) => {
    if (nextMode === mode) {
      setModeMenuOpen(false)
      return
    }
    const defaultPick = nextMode === 'list' ? 'list-rec-single' : 'one-rec-single'
    onPickChange({ mode: nextMode, pickId: defaultPick })
    setModeMenuOpen(false)
  }

  const selectTypeRow = (row) => {
    onPickChange({ mode, pickId: row.pickId })
    setTypeMenuOpen(false)
    setSearchQuery('')
  }

  return (
    <div ref={wrapperRef} className="shopify-metafield-type-picker position-relative w-100">
      <div ref={shellRef} style={shellStyle}>
        <button
          type="button"
          style={modeTriggerStyle}
          aria-expanded={modeMenuOpen}
          onClick={() => {
            setModeMenuOpen((o) => !o)
            setTypeMenuOpen(false)
          }}
        >
          <span style={pillStyle}>
            {mode === 'list' ? 'List' : 'One'}
            <i className="bi bi-chevron-down small opacity-75" />
          </span>
        </button>

        <button
          type="button"
          style={typeTriggerStyle}
          aria-expanded={typeMenuOpen}
          onClick={() => {
            setTypeMenuOpen((o) => !o)
            setModeMenuOpen(false)
          }}
        >
          <span
            className="text-truncate text-start"
            style={{
              fontWeight: 500,
              fontSize: '0.875rem',
              color: displayLabel === 'Select type' ? MUTED : TEXT,
            }}
          >
            {displayLabel}
          </span>
          <i className="bi bi-arrow-down-up flex-shrink-0 opacity-50" style={{ fontSize: '0.85rem' }} />
        </button>
      </div>

      {modeMenuOpen
        && modeMenuFixedStyle
        && createPortal(
          <div
            ref={modeMenuPortalRef}
            style={{
              ...modeMenuFixedStyle,
              borderRadius: '10px',
              border: `1px solid ${MENU_BORDER}`,
              background: MENU_BG,
              boxShadow: '0 12px 32px rgba(0,0,0,0.45)',
              padding: '6px',
            }}
          >
            <button
              type="button"
              style={{
                width: '100%',
                border: 0,
                borderRadius: '8px',
                padding: '10px 12px',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: '10px',
                background: mode === 'one' ? 'rgba(255,255,255,0.08)' : 'transparent',
                color: TEXT,
                fontSize: '0.875rem',
              }}
              onClick={() => setMode('one')}
            >
              <span className="d-flex align-items-center gap-2">
                <i className="bi bi-1-circle" />
                One value
              </span>
              {mode === 'one' && <i className="bi bi-check-lg text-info" />}
            </button>
            <button
              type="button"
              style={{
                width: '100%',
                border: 0,
                borderRadius: '8px',
                padding: '10px 12px',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: '10px',
                background: mode === 'list' ? 'rgba(255,255,255,0.08)' : 'transparent',
                color: TEXT,
                fontSize: '0.875rem',
                marginTop: '4px',
              }}
              onClick={() => setMode('list')}
            >
              <span className="d-flex align-items-center gap-2">
                <i className="bi bi-list-ul" />
                List of values
              </span>
              {mode === 'list' && <i className="bi bi-check-lg text-info" />}
            </button>
          </div>,
          document.body
        )}

      {typeMenuOpen
        && typeMenuFixedStyle
        && createPortal(
          <div
            ref={typeMenuPortalRef}
            style={{
              ...typeMenuFixedStyle,
              display: 'flex',
              flexDirection: 'column',
              borderRadius: '10px',
              border: `1px solid ${MENU_BORDER}`,
              background: MENU_BG,
              boxShadow: '0 12px 32px rgba(0,0,0,0.45)',
              overflow: 'hidden',
            }}
          >
            <div style={{ padding: '8px', borderBottom: `1px solid ${MENU_BORDER}` }}>
              <div
                className="d-flex align-items-center gap-2 rounded px-2"
                style={{
                  border: `1px solid ${SHELL_BORDER}`,
                  background: SHELL_BG,
                  minHeight: '34px',
                }}
              >
                <i className="bi bi-search opacity-50" />
                <input
                  ref={searchInputRef}
                  type="search"
                  className="form-control form-control-sm border-0 shadow-none bg-transparent text-white"
                  placeholder="Search"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  style={{ fontSize: '0.875rem' }}
                />
              </div>
            </div>
            <div
              style={{
                overflowY: 'auto',
                padding: '4px 6px 8px',
                flex: 1,
                minHeight: 0,
              }}
            >
              {filteredMenu.length === 0 ? (
                <div className="text-center py-3 small" style={{ color: MUTED }}>
                  No types match your search
                </div>
              ) : (
                filteredMenu.map(({ group, items }, gi) => (
                  <div key={group}>
                    {gi > 0 && (
                      <div
                        style={{
                          height: '1px',
                          background: MENU_BORDER,
                          margin: '8px 4px',
                        }}
                      />
                    )}
                    <div
                      style={{
                        fontSize: '0.7rem',
                        fontWeight: 700,
                        color: MUTED,
                        textTransform: 'uppercase',
                        letterSpacing: '0.06em',
                        padding: '8px 10px 4px',
                      }}
                    >
                      {group}
                    </div>
                    {items.map((row) => {
                      const active = activePickId === row.pickId
                      return (
                        <button
                          key={row.pickId}
                          type="button"
                          style={{
                            width: '100%',
                            border: 0,
                            borderRadius: '8px',
                            padding: '9px 10px',
                            display: 'flex',
                            alignItems: 'center',
                            gap: '10px',
                            background: active ? 'rgba(255,255,255,0.1)' : 'transparent',
                            color: TEXT,
                            fontSize: '0.875rem',
                            textAlign: 'left',
                          }}
                          onClick={() => selectTypeRow(row)}
                        >
                          <i className={`bi ${row.icon} flex-shrink-0 opacity-90`} style={{ width: '1.1rem' }} />
                          <span className="flex-grow-1 text-truncate">{row.label}</span>
                          {row.hasSubmenu && (
                            <i className="bi bi-chevron-right flex-shrink-0 opacity-50 small" />
                          )}
                          {active && <i className="bi bi-check-lg flex-shrink-0 text-info" />}
                        </button>
                      )
                    })}
                  </div>
                ))
              )}
            </div>
          </div>,
          document.body
        )}
    </div>
  )
}

export default ShopifyMetafieldTypePicker
