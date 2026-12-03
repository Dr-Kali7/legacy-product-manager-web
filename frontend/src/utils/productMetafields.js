/**
 * PIM product metafields: values live on the product as a string map (definition ids as keys).
 */

/**
 * @param {Record<string, unknown>|null|undefined} metafields
 * @returns {Record<string, string>}
 */
export function normalizeProductMetafieldsMap(metafields) {
  const out = {}
  if (typeof metafields !== 'object' || metafields === null || Array.isArray(metafields)) {
    return out
  }
  for (const [k, v] of Object.entries(metafields)) {
    out[String(k)] = v != null ? String(v) : ''
  }
  return out
}
