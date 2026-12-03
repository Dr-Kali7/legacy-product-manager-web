/**
 * Shopify metafield definition types — aligned with
 * https://shopify.dev/docs/apps/build/metafields/list-of-data-types
 */

export const SHOPIFY_METAFIELD_TYPE_OPTIONS = [
  // Basic types
  { type: 'single_line_text_field', label: 'Single line text', group: 'Basic types' },
  { type: 'multi_line_text_field', label: 'Multi-line text', group: 'Basic types' },
  { type: 'rich_text_field', label: 'Rich text', group: 'Basic types' },
  { type: 'url', label: 'URL', group: 'Basic types' },
  { type: 'boolean', label: 'True or false', group: 'Basic types' },
  { type: 'number_integer', label: 'Integer', group: 'Basic types' },
  { type: 'number_decimal', label: 'Decimal', group: 'Basic types' },
  { type: 'date', label: 'Date', group: 'Basic types' },
  { type: 'date_time', label: 'Date and time', group: 'Basic types' },
  { type: 'color', label: 'Color', group: 'Basic types' },
  { type: 'id', label: 'ID', group: 'Basic types' },
  { type: 'json', label: 'JSON', group: 'Basic types' },
  { type: 'link', label: 'Link', group: 'Basic types' },
  { type: 'money', label: 'Money', group: 'Basic types' },
  { type: 'dimension', label: 'Dimension', group: 'Basic types' },
  { type: 'volume', label: 'Volume', group: 'Basic types' },
  { type: 'weight', label: 'Weight', group: 'Basic types' },
  { type: 'rating', label: 'Rating', group: 'Basic types' },
  // Reference types
  { type: 'product_reference', label: 'Product reference', group: 'Reference types' },
  { type: 'variant_reference', label: 'Variant reference', group: 'Reference types' },
  { type: 'collection_reference', label: 'Collection reference', group: 'Reference types' },
  { type: 'article_reference', label: 'Article reference', group: 'Reference types' },
  { type: 'page_reference', label: 'Page reference', group: 'Reference types' },
  { type: 'file_reference', label: 'File reference', group: 'Reference types' },
  { type: 'metaobject_reference', label: 'Metaobject reference', group: 'Reference types' },
  { type: 'mixed_reference', label: 'Mixed metaobject reference', group: 'Reference types' },
  { type: 'customer_reference', label: 'Customer reference', group: 'Reference types' },
  { type: 'company_reference', label: 'Company reference', group: 'Reference types' },
  {
    type: 'product_taxonomy_value_reference',
    label: 'Product taxonomy value reference',
    group: 'Reference types',
  },
  // List types
  { type: 'list.single_line_text_field', label: 'List of single line text', group: 'List types' },
  { type: 'list.url', label: 'List of URLs', group: 'List types' },
  { type: 'list.color', label: 'List of colors', group: 'List types' },
  { type: 'list.date', label: 'List of dates', group: 'List types' },
  { type: 'list.date_time', label: 'List of dates and times', group: 'List types' },
  { type: 'list.number_integer', label: 'List of integers', group: 'List types' },
  { type: 'list.number_decimal', label: 'List of decimals', group: 'List types' },
  { type: 'list.dimension', label: 'List of dimensions', group: 'List types' },
  { type: 'list.volume', label: 'List of volumes', group: 'List types' },
  { type: 'list.weight', label: 'List of weights', group: 'List types' },
  { type: 'list.rating', label: 'List of ratings', group: 'List types' },
  { type: 'list.id', label: 'List of IDs', group: 'List types' },
  { type: 'list.link', label: 'List of links', group: 'List types' },
  { type: 'list.product_reference', label: 'List of product references', group: 'List types' },
  { type: 'list.variant_reference', label: 'List of variant references', group: 'List types' },
  { type: 'list.collection_reference', label: 'List of collection references', group: 'List types' },
  { type: 'list.article_reference', label: 'List of article references', group: 'List types' },
  { type: 'list.page_reference', label: 'List of page references', group: 'List types' },
  { type: 'list.file_reference', label: 'List of file references', group: 'List types' },
  { type: 'list.metaobject_reference', label: 'List of metaobject references', group: 'List types' },
  { type: 'list.mixed_reference', label: 'List of mixed metaobject references', group: 'List types' },
  { type: 'list.customer_reference', label: 'List of customer references', group: 'List types' },
  {
    type: 'list.product_taxonomy_value_reference',
    label: 'List of product taxonomy value references',
    group: 'List types',
  },
]

export const SUPPORTED_SHOPIFY_METAFIELD_TYPES = SHOPIFY_METAFIELD_TYPE_OPTIONS.map(
  ({ type }) => type
)

export const SHOPIFY_METAFIELD_TYPE_GROUPS = SHOPIFY_METAFIELD_TYPE_OPTIONS.reduce(
  (groups, option) => {
    if (!groups[option.group]) {
      groups[option.group] = []
    }
    groups[option.group].push(option)
    return groups
  },
  {}
)

/**
 * Shopify Admin–style type picker (groups + labels mirror the metafields UI).
 * `pickId` is stable; `type` is the Admin API metafield type string.
 */
export const SHOPIFY_ADMIN_METAFIELD_MENU_ONE = [
  {
    group: 'Recommended',
    items: [
      { pickId: 'one-rec-single', label: 'Single line text', type: 'single_line_text_field', icon: 'bi-type' },
      {
        pickId: 'one-rec-choice',
        label: 'Choice list (Single line text)',
        type: 'single_line_text_field',
        icon: 'bi-ui-checks',
        requiresChoices: true,
      },
      { pickId: 'one-rec-multi', label: 'Multi-line text', type: 'multi_line_text_field', icon: 'bi-text-paragraph' },
      { pickId: 'one-rec-int', label: 'Integer', type: 'number_integer', icon: 'bi-hash' },
      { pickId: 'one-rec-file', label: 'Image (File)', type: 'file_reference', icon: 'bi-file-earmark-image' },
      { pickId: 'one-rec-meta', label: 'Metaobject', type: 'metaobject_reference', icon: 'bi-boxes', hasSubmenu: true },
    ],
  },
  {
    group: 'Text',
    items: [
      { pickId: 'one-txt-multi', label: 'Multi-line text', type: 'multi_line_text_field', icon: 'bi-text-paragraph' },
      { pickId: 'one-txt-rich', label: 'Rich text', type: 'rich_text_field', icon: 'bi-body-text' },
      { pickId: 'one-txt-single', label: 'Single line text', type: 'single_line_text_field', icon: 'bi-type' },
      {
        pickId: 'one-txt-choice',
        label: 'Choice list (Single line text)',
        type: 'single_line_text_field',
        icon: 'bi-ui-checks',
        requiresChoices: true,
      },
      { pickId: 'one-txt-email', label: 'Email (Single line text)', type: 'single_line_text_field', icon: 'bi-envelope' },
    ],
  },
  {
    group: 'Media',
    items: [
      { pickId: 'one-med-file', label: 'File', type: 'file_reference', icon: 'bi-file-earmark' },
    ],
  },
  {
    group: 'Numbers',
    items: [
      { pickId: 'one-num-decimal', label: 'Decimal', type: 'number_decimal', icon: 'bi-calculator' },
      { pickId: 'one-num-bool', label: 'True or false', type: 'boolean', icon: 'bi-toggle2-on' },
      { pickId: 'one-num-rating', label: 'Rating', type: 'rating', icon: 'bi-star' },
    ],
  },
  {
    group: 'Dates',
    items: [
      { pickId: 'one-date-date', label: 'Date', type: 'date', icon: 'bi-calendar3' },
      { pickId: 'one-date-dt', label: 'Date and time', type: 'date_time', icon: 'bi-calendar2-event' },
    ],
  },
  {
    group: 'Other',
    items: [
      { pickId: 'one-oth-url', label: 'URL', type: 'url', icon: 'bi-link-45deg' },
      { pickId: 'one-oth-color', label: 'Color', type: 'color', icon: 'bi-palette' },
      { pickId: 'one-oth-id', label: 'ID', type: 'id', icon: 'bi-fingerprint' },
      { pickId: 'one-oth-json', label: 'JSON', type: 'json', icon: 'bi-braces' },
      { pickId: 'one-oth-link', label: 'Link', type: 'link', icon: 'bi-box-arrow-up-right' },
      { pickId: 'one-oth-money', label: 'Money', type: 'money', icon: 'bi-currency-dollar' },
      { pickId: 'one-oth-dim', label: 'Dimension', type: 'dimension', icon: 'bi-rulers' },
      { pickId: 'one-oth-vol', label: 'Volume', type: 'volume', icon: 'bi-droplet' },
      { pickId: 'one-oth-weight', label: 'Weight', type: 'weight', icon: 'bi-box' },
    ],
  },
  {
    group: 'Category references',
    items: [
      { pickId: 'one-ref-product', label: 'Product', type: 'product_reference', icon: 'bi-bag' },
      { pickId: 'one-ref-variant', label: 'Variant', type: 'variant_reference', icon: 'bi-box-seam' },
      { pickId: 'one-ref-collection', label: 'Collection', type: 'collection_reference', icon: 'bi-grid-3x3' },
      { pickId: 'one-ref-page', label: 'Page', type: 'page_reference', icon: 'bi-file-earmark-text' },
      { pickId: 'one-ref-article', label: 'Article', type: 'article_reference', icon: 'bi-newspaper' },
      { pickId: 'one-ref-customer', label: 'Customer', type: 'customer_reference', icon: 'bi-person' },
      { pickId: 'one-ref-company', label: 'Company', type: 'company_reference', icon: 'bi-building' },
      {
        pickId: 'one-ref-taxonomy',
        label: 'Product taxonomy value',
        type: 'product_taxonomy_value_reference',
        icon: 'bi-diagram-3',
      },
      { pickId: 'one-ref-mixed', label: 'Mixed metaobject', type: 'mixed_reference', icon: 'bi-shuffle' },
    ],
  },
]

export const SHOPIFY_ADMIN_METAFIELD_MENU_LIST = [
  {
    group: 'Recommended',
    items: [
      { pickId: 'list-rec-single', label: 'Single line text', type: 'list.single_line_text_field', icon: 'bi-type' },
      { pickId: 'list-rec-url', label: 'URL', type: 'list.url', icon: 'bi-link-45deg' },
      { pickId: 'list-rec-int', label: 'Integer', type: 'list.number_integer', icon: 'bi-hash' },
      { pickId: 'list-rec-file', label: 'File', type: 'list.file_reference', icon: 'bi-file-earmark' },
    ],
  },
  {
    group: 'Text',
    items: [
      { pickId: 'list-txt-color', label: 'Color', type: 'list.color', icon: 'bi-palette' },
      { pickId: 'list-txt-link', label: 'Link', type: 'list.link', icon: 'bi-box-arrow-up-right' },
      { pickId: 'list-txt-id', label: 'ID', type: 'list.id', icon: 'bi-fingerprint' },
    ],
  },
  {
    group: 'Numbers',
    items: [
      { pickId: 'list-num-dec', label: 'Decimal', type: 'list.number_decimal', icon: 'bi-calculator' },
      { pickId: 'list-num-rating', label: 'Rating', type: 'list.rating', icon: 'bi-star' },
    ],
  },
  {
    group: 'Dates',
    items: [
      { pickId: 'list-date', label: 'Date', type: 'list.date', icon: 'bi-calendar3' },
      { pickId: 'list-datetime', label: 'Date and time', type: 'list.date_time', icon: 'bi-calendar2-event' },
    ],
  },
  {
    group: 'Measurements',
    items: [
      { pickId: 'list-ms-dim', label: 'Dimension', type: 'list.dimension', icon: 'bi-rulers' },
      { pickId: 'list-ms-vol', label: 'Volume', type: 'list.volume', icon: 'bi-droplet' },
      { pickId: 'list-ms-w', label: 'Weight', type: 'list.weight', icon: 'bi-box' },
    ],
  },
  {
    group: 'Category references',
    items: [
      { pickId: 'list-ref-product', label: 'Product', type: 'list.product_reference', icon: 'bi-bag' },
      { pickId: 'list-ref-variant', label: 'Variant', type: 'list.variant_reference', icon: 'bi-box-seam' },
      { pickId: 'list-ref-coll', label: 'Collection', type: 'list.collection_reference', icon: 'bi-grid-3x3' },
      { pickId: 'list-ref-page', label: 'Page', type: 'list.page_reference', icon: 'bi-file-earmark-text' },
      { pickId: 'list-ref-article', label: 'Article', type: 'list.article_reference', icon: 'bi-newspaper' },
      { pickId: 'list-ref-cust', label: 'Customer', type: 'list.customer_reference', icon: 'bi-person' },
      {
        pickId: 'list-ref-tax',
        label: 'Product taxonomy value',
        type: 'list.product_taxonomy_value_reference',
        icon: 'bi-diagram-3',
      },
      { pickId: 'list-ref-meta', label: 'Metaobject', type: 'list.metaobject_reference', icon: 'bi-boxes' },
      { pickId: 'list-ref-mixed', label: 'Mixed metaobject', type: 'list.mixed_reference', icon: 'bi-shuffle' },
    ],
  },
]

function indexMenuByPickId(menu) {
  const byId = {}
  menu.forEach(({ items }) => {
    items.forEach((item) => {
      byId[item.pickId] = item
    })
  })
  return byId
}

export const METAFIELD_PICK_BY_ID_ONE = indexMenuByPickId(SHOPIFY_ADMIN_METAFIELD_MENU_ONE)
export const METAFIELD_PICK_BY_ID_LIST = indexMenuByPickId(SHOPIFY_ADMIN_METAFIELD_MENU_LIST)

export const DEFAULT_METAFIELD_PICK = { mode: 'one', pickId: 'one-rec-single' }

export function resolveMetafieldPickToApiType(pick) {
  const p = pick && typeof pick === 'object' ? pick : DEFAULT_METAFIELD_PICK
  const reg = p.mode === 'list' ? METAFIELD_PICK_BY_ID_LIST : METAFIELD_PICK_BY_ID_ONE
  const row = reg[p.pickId]
  return row?.type || 'multi_line_text_field'
}

export function getMetafieldLabelForPick(pick) {
  const p = pick && typeof pick === 'object' ? pick : DEFAULT_METAFIELD_PICK
  const reg = p.mode === 'list' ? METAFIELD_PICK_BY_ID_LIST : METAFIELD_PICK_BY_ID_ONE
  return reg[p.pickId]?.label || 'Select type'
}

export function pickRequiresChoiceOptions(pick) {
  const p = pick && typeof pick === 'object' ? pick : DEFAULT_METAFIELD_PICK
  const row = METAFIELD_PICK_BY_ID_ONE[p.pickId]
  return Boolean(row?.requiresChoices)
}

/** Types whose values in the Admin API are JSON objects (not arrays). */
export const SHOPIFY_JSON_OBJECT_METAFIELD_TYPES = new Set([
  'link',
  'money',
  'dimension',
  'volume',
  'weight',
  'rating',
  'rich_text_field',
])

export const SHOPIFY_REFERENCE_METAFIELD_TYPES = new Set([
  'article_reference',
  'collection_reference',
  'company_reference',
  'customer_reference',
  'file_reference',
  'metaobject_reference',
  'mixed_reference',
  'page_reference',
  'product_reference',
  'product_taxonomy_value_reference',
  'variant_reference',
])

/**
 * Describes the auxiliary field shown when adding a category metafield (default value / options).
 */
export function getMetafieldAuxiliaryFieldSpec(shopifyType, { isChoiceList }) {
  const t = String(shopifyType || '').trim()

  if (!t) {
    return { kind: 'none', label: 'Value', helper: '', placeholder: '', required: false }
  }

  if (t === 'single_line_text_field' && isChoiceList) {
    return {
      kind: 'choice_options',
      label: 'Choice options',
      helper: 'Separate options with commas or slashes (e.g. red / blue / green).',
      placeholder: 'value1/value2/... or value1,value2,...',
      required: true,
    }
  }

  if (t === 'single_line_text_field') {
    return {
      kind: 'default_text',
      label: 'Default value',
      helper: 'Optional single-line default for new products.',
      placeholder: 'Optional text',
    }
  }

  if (t === 'multi_line_text_field') {
    return {
      kind: 'default_textarea',
      label: 'Default value',
      helper: 'Optional multi-line default.',
      rows: 4,
    }
  }

  if (t === 'json') {
    return {
      kind: 'json_value',
      label: 'Default JSON',
      helper: 'Any valid JSON value.',
      placeholder: 'null',
      rows: 6,
      validateJson: true,
      expectJsonArray: false,
      expectJsonObject: false,
    }
  }

  if (t === 'rich_text_field') {
    return {
      kind: 'json_value',
      label: 'Default rich text (JSON)',
      helper: 'Rich text document as JSON (Shopify rich text schema).',
      placeholder: '{"type":"root","children":[]}',
      rows: 8,
      validateJson: true,
      expectJsonArray: false,
      expectJsonObject: true,
    }
  }

  if (SHOPIFY_JSON_OBJECT_METAFIELD_TYPES.has(t)) {
    return {
      kind: 'json_value',
      label: 'Default value (JSON object)',
      helper: 'JSON object in the format Shopify expects for this type.',
      placeholder: '{}',
      rows: 6,
      validateJson: true,
      expectJsonArray: false,
      expectJsonObject: true,
    }
  }

  if (t === 'boolean') {
    return {
      kind: 'boolean_select',
      label: 'Default value',
      helper: 'Optional default true/false for new products.',
    }
  }

  if (t === 'number_integer') {
    return {
      kind: 'integer',
      label: 'Default value',
      helper: 'Optional whole number.',
      placeholder: '0',
    }
  }

  if (t === 'number_decimal') {
    return {
      kind: 'decimal',
      label: 'Default value',
      helper: 'Optional decimal.',
      placeholder: '0.0',
    }
  }

  if (t === 'date') {
    return {
      kind: 'date',
      label: 'Default value',
      helper: 'Date as YYYY-MM-DD.',
    }
  }

  if (t === 'date_time') {
    return {
      kind: 'datetime',
      label: 'Default value',
      helper: 'ISO 8601 without timezone (e.g. 2024-01-01T12:30:00).',
      placeholder: '2024-01-01T12:30:00',
    }
  }

  if (t === 'color') {
    return {
      kind: 'color',
      label: 'Default color',
      helper: 'Hex color #RGB or #RRGGBB.',
    }
  }

  if (t === 'url') {
    return {
      kind: 'url',
      label: 'Default URL',
      helper: 'Allowed schemes: https, http, mailto, sms, tel.',
      placeholder: 'https://',
    }
  }

  if (t === 'id') {
    return {
      kind: 'id_text',
      label: 'Default ID',
      helper: 'Single-line text, max 255 characters.',
    }
  }

  if (t === 'file_reference') {
    return {
      kind: 'file_reference',
      label: 'File (image)',
    }
  }

  if (SHOPIFY_REFERENCE_METAFIELD_TYPES.has(t)) {
    return {
      kind: 'reference_gid',
      label: 'Default reference',
      helper: 'Shopify GID for this resource type.',
      placeholder: 'gid://shopify/...',
    }
  }

  if (t.startsWith('list.')) {
    const inner = t.slice(5)
    const listFile = inner === 'file_reference'
    return {
      kind: 'list_json',
      label: listFile ? 'Files (images)' : 'Default list (JSON array)',
      helper: listFile
        ? ''
        : 'JSON array in Shopify’s format for this list type.',
      placeholder: listFile ? '' : '[]',
      rows: 5,
      validateJson: !listFile,
      expectJsonArray: !listFile,
      showListImageUpload: listFile,
      listFileUploadOnly: listFile,
    }
  }

  return {
    kind: 'default_textarea',
    label: 'Default value',
    helper: 'Stored as text for this metafield type.',
    rows: 3,
  }
}

export function validateMetafieldAuxiliaryInput(shopifyType, isChoiceList, rawString) {
  const spec = getMetafieldAuxiliaryFieldSpec(shopifyType, { isChoiceList })
  const raw = String(rawString ?? '').trim()

  if (spec.kind === 'choice_options') {
    const opts = parseValueOptions(raw)
    if (spec.required && opts.length === 0) {
      return 'Add at least one choice option.'
    }
    return null
  }

  if (!raw) {
    return null
  }

  if (spec.kind === 'boolean_select') {
    const v = raw.toLowerCase()
    if (v !== 'true' && v !== 'false') {
      return 'Select True, False, or leave empty.'
    }
    return null
  }

  if (spec.validateJson) {
    let parsed
    try {
      parsed = JSON.parse(raw)
    } catch {
      return 'Enter valid JSON.'
    }
    if (spec.expectJsonArray && !Array.isArray(parsed)) {
      return 'Use a JSON array [...].'
    }
    if (
      spec.expectJsonObject
      && (parsed === null || Array.isArray(parsed) || typeof parsed !== 'object')
    ) {
      return 'Use a JSON object {...}.'
    }
  }

  return null
}

export function buildMetafieldDefinitionFromAuxiliary(shopifyType, isChoiceList, rawString) {
  const spec = getMetafieldAuxiliaryFieldSpec(shopifyType, { isChoiceList })
  const raw = String(rawString ?? '').trim()

  if (spec.kind === 'choice_options') {
    return {
      value_options: parseValueOptions(raw),
      default_value: '',
    }
  }

  if (spec.kind === 'boolean_select' && raw) {
    return {
      value_options: [],
      default_value: raw.toLowerCase() === 'true' ? 'true' : 'false',
    }
  }

  if (spec.kind === 'list_json' && spec.listFileUploadOnly) {
    return {
      value_options: [],
      default_value: raw || '[]',
    }
  }

  return {
    value_options: [],
    default_value: raw,
  }
}

export const getMetafieldTypeLabel = (type, definition = null) => {
  if (
    type === 'single_line_text_field'
    && Array.isArray(definition?.value_options)
    && definition.value_options.length > 0
  ) {
    return 'Choice list (Single line text)'
  }

  const match = SHOPIFY_METAFIELD_TYPE_OPTIONS.find((option) => option.type === type)
  if (match) {
    return match.label
  }

  if (type && typeof type === 'string') {
    return type.replace(/_/g, ' ').replace(/\./g, ' · ')
  }

  return 'Multi-line text'
}

export const normalizeCategoryMetafieldDefinition = (rawDefinition) => {
  if (rawDefinition && typeof rawDefinition === 'object' && !Array.isArray(rawDefinition)) {
    const legacyLocale = rawDefinition.shopify_locale
      ? String(rawDefinition.shopify_locale).trim().toUpperCase()
      : ''
    const legacyValueType = String(rawDefinition.value_type || '').trim().toLowerCase()
    let shopifyType = String(rawDefinition.shopify_type || '').trim()

    if (!shopifyType) {
      if (legacyValueType === 'text_option') {
        shopifyType = 'single_line_text_field'
      } else if (legacyValueType === 'normal_text') {
        shopifyType = 'multi_line_text_field'
      }
    }

    if (!SUPPORTED_SHOPIFY_METAFIELD_TYPES.includes(shopifyType)) {
      shopifyType = 'multi_line_text_field'
    }

    const valueOptions = Array.isArray(rawDefinition.value_options)
      ? rawDefinition.value_options
          .map((option) => String(option).trim())
          .filter(Boolean)
      : typeof rawDefinition.value_options === 'string'
        ? rawDefinition.value_options
            .split(',')
            .map((option) => option.trim())
            .filter(Boolean)
        : []

    return {
      value_type: (
        shopifyType === 'single_line_text_field' && valueOptions.length > 0
          ? 'text_option'
          : 'normal_text'
      ),
      shopify_type: shopifyType,
      default_value: rawDefinition.default_value ? String(rawDefinition.default_value) : '',
      value_options: valueOptions,
      source: rawDefinition.source ? String(rawDefinition.source).toLowerCase() : 'pim',
      shopify_locale: legacyLocale && legacyLocale !== 'MULTI' ? legacyLocale : '',
      shopify_locales: Array.isArray(rawDefinition.shopify_locales)
        ? rawDefinition.shopify_locales
            .map((locale) => String(locale).trim().toUpperCase())
            .filter((locale) => Boolean(locale) && locale !== 'MULTI')
        : legacyLocale && legacyLocale !== 'MULTI'
          ? [legacyLocale]
          : [],
      shopify_name: rawDefinition.shopify_name ? String(rawDefinition.shopify_name) : '',
    }
  }

  return {
    value_type: 'normal_text',
    shopify_type: 'multi_line_text_field',
    default_value: rawDefinition ? String(rawDefinition) : '',
    value_options: [],
    source: 'pim',
    shopify_locale: '',
    shopify_locales: [],
    shopify_name: '',
  }
}

/** Category metafields: new shape is a list of global definition UUIDs; legacy shape is an object map. */
export const normalizeCategoryMetafieldIds = (rawMetafields) => {
  if (!rawMetafields) return []
  if (Array.isArray(rawMetafields)) {
    return rawMetafields.map((x) => String(x).trim()).filter(Boolean)
  }
  if (typeof rawMetafields === 'object') {
    return Object.keys(rawMetafields)
      .map((k) => String(k).trim())
      .filter(Boolean)
  }
  return []
}

/**
 * Build id -> definition map for UI. When the category stores a list of ids, pass `definitionsById`
 * from GET /metafields (id -> document).
 */
export const normalizeCategoryMetafields = (rawMetafields, definitionsById = {}) => {
  const ids = normalizeCategoryMetafieldIds(rawMetafields)
  if (ids.length && Array.isArray(rawMetafields)) {
    const normalized = {}
    ids.forEach((id) => {
      const doc = definitionsById[id]
      normalized[id] = doc
        ? normalizeCategoryMetafieldDefinition({
            shopify_type: doc.shopify_type,
            value_type: doc.value_type,
            default_value: doc.default_value,
            value_options: doc.value_options,
            source: doc.source,
          })
        : normalizeCategoryMetafieldDefinition({
            shopify_type: 'multi_line_text_field',
            default_value: '',
            value_options: [],
          })
    })
    return normalized
  }

  const source = rawMetafields && typeof rawMetafields === 'object' ? rawMetafields : {}
  const normalized = {}

  Object.entries(source).forEach(([key, value]) => {
    normalized[key] = normalizeCategoryMetafieldDefinition(value)
  })

  return normalized
}

export const parseValueOptions = (rawOptions) =>
  String(rawOptions || '')
    .split(/[,/]/)
    .map((item) => item.trim())
    .filter(Boolean)
    .filter((value, index, arr) => arr.indexOf(value) === index)

export const metafieldTypeSupportsChoices = (shopifyType) =>
  shopifyType === 'single_line_text_field'

export const formatMetafieldLabel = (key) =>
  String(key || '')
    .replace(/[_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/\b\w/g, (char) => char.toUpperCase())
