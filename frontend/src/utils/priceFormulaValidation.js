/**
 * Channel price formulas: only + - * / ( ), decimal numbers, and VAT, Price, Commission.
 * @param {string|null|undefined} value
 * @returns {{ valid: boolean, normalized: string|null, error: string|null }}
 */
export function validatePriceFormula(value) {
  if (value == null) {
    return { valid: true, normalized: null, error: null }
  }
  const s = String(value).trim()
  if (!s) {
    return { valid: true, normalized: '', error: null }
  }

  const vars = ['Commission', 'Price', 'VAT']
  const numRe = /^(\d+\.\d*|\.\d+|\d+)/
  const tokens = []
  let i = 0
  const n = s.length

  while (i < n) {
    const c = s[i]
    if (/\s/.test(c)) {
      i += 1
      continue
    }
    if ('+-*/()'.includes(c)) {
      tokens.push({ type: 'op', value: c })
      i += 1
      continue
    }
    const numMatch = s.slice(i).match(numRe)
    if (numMatch) {
      tokens.push({ type: 'num', value: numMatch[1] })
      i += numMatch[1].length
      continue
    }
    let matched = false
    for (const v of vars) {
      if (s.startsWith(v, i)) {
        tokens.push({ type: 'var', value: v })
        i += v.length
        matched = true
        break
      }
    }
    if (!matched) {
      return {
        valid: false,
        normalized: null,
        error: `Invalid character or unknown word near position ${i + 1}`,
      }
    }
  }

  if (tokens.length === 0) {
    return { valid: true, normalized: '', error: null }
  }

  let pos = 0
  const peek = () => tokens[pos]
  const consume = () => tokens[pos++]

  function parseExpression() {
    parseTerm()
    while (peek() && peek().type === 'op' && (peek().value === '+' || peek().value === '-')) {
      consume()
      parseTerm()
    }
  }

  function parseTerm() {
    parseFactor()
    while (peek() && peek().type === 'op' && (peek().value === '*' || peek().value === '/')) {
      consume()
      parseFactor()
    }
  }

  function parseFactor() {
    const t = peek()
    if (!t) {
      throw new Error('Incomplete expression')
    }
    if (t.type === 'op' && (t.value === '+' || t.value === '-')) {
      consume()
      parseFactor()
      return
    }
    if (t.type === 'num' || t.type === 'var') {
      consume()
      return
    }
    if (t.type === 'op' && t.value === '(') {
      consume()
      parseExpression()
      const t2 = peek()
      if (!t2 || t2.type !== 'op' || t2.value !== ')') {
        throw new Error("Expected closing ')'")
      }
      consume()
      return
    }
    throw new Error(`Unexpected '${t.value}' in expression`)
  }

  try {
    parseExpression()
  } catch (e) {
    return { valid: false, normalized: null, error: e.message || 'Invalid expression' }
  }
  if (pos !== tokens.length) {
    return { valid: false, normalized: null, error: 'Unexpected extra characters in expression' }
  }
  return { valid: true, normalized: s, error: null }
}
