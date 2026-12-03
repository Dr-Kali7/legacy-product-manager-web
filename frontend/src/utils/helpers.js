/**
 * Utility Functions for Product Manager Web Application
 * React-compatible utility functions
 */

// Format currency
export function formatCurrency(amount, currency = 'EUR') {
  if (amount === null || amount === undefined) return 'N/A';
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: currency
  }).format(amount);
}

// Format date
export function formatDate(dateString) {
  if (!dateString) return 'N/A';
  return new Date(dateString).toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  });
}

// Truncate text
export function truncateText(text, maxLength = 100) {
  if (!text) return '';
  if (text.length <= maxLength) return text;
  return text.substring(0, maxLength) + '...';
}

// Debounce function for performance optimization
export function debounce(func, wait, immediate) {
  let timeout;
  return function executedFunction(...args) {
    const later = () => {
      timeout = null;
      if (!immediate) func(...args);
    };
    const callNow = immediate && !timeout;
    clearTimeout(timeout);
    timeout = setTimeout(later, wait);
    if (callNow) func(...args);
  };
}

// Throttle function for scroll events
export function throttle(func, limit) {
  let inThrottle;
  return function() {
    const args = arguments;
    const context = this;
    if (!inThrottle) {
      func.apply(context, args);
      inThrottle = true;
      setTimeout(() => inThrottle = false, limit);
    }
  };
}

// Copy text to clipboard robustly
export async function copyToClipboard(text) {
  // 1) Modern API (HTTPS or localhost)
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (e) { /* fall through */ }
  }

  // 2) oncopy data-injection hack (most reliable fallback)
  let success = false;
  const onCopy = (e) => {
    try {
      e.clipboardData.setData('text/plain', text);
      e.preventDefault();
      success = true;
    } catch (_) { /* ignore */ }
  };
  document.addEventListener('copy', onCopy, { once: true });
  try {
    if (document.execCommand('copy') && success) return true;
  } catch (_) { /* ignore */ }

  // 3) Visible selection fallback
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.readOnly = true;
  ta.style.position = 'fixed';
  ta.style.top = '-1000px';
  ta.style.opacity = '0';
  document.body.appendChild(ta);

  // iOS-friendly selection
  const range = document.createRange();
  range.selectNodeContents(ta);
  const sel = getSelection();
  sel.removeAllRanges(); sel.addRange(range);
  ta.setSelectionRange(0, ta.value.length);

  let ok = false;
  try { ok = document.execCommand('copy'); } catch (_) { ok = false; }
  document.body.removeChild(ta);
  return ok;
}

// Get toast icon
export function getToastIcon(type) {
  switch (type) {
    case 'success': return 'check-circle-fill';
    case 'error': return 'exclamation-triangle-fill';
    case 'warning': return 'exclamation-triangle-fill';
    case 'info': 
    default: return 'info-circle-fill';
  }
}

// Get toast title
export function getToastTitle(type) {
  switch (type) {
    case 'success': return 'Success';
    case 'error': return 'Error';
    case 'warning': return 'Warning';
    case 'info': 
    default: return 'Information';
  }
}

// Get toast background class
export function getToastBackgroundClass(type) {
  switch (type) {
    case 'success': return 'bg-success';
    case 'error': return 'bg-danger';
    case 'warning': return 'bg-warning';
    case 'info': 
    default: return 'bg-info';
  }
}

