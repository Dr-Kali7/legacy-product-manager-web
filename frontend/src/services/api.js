/**
 * API Client for Product Manager Web Application
 * Functional approach for React compatibility
 */

class ApiClient {
  constructor() {
    this.baseUrl = `${window.location.protocol}//${window.location.host}/api`;
    this.token = localStorage.getItem('auth_token');
    this.cache = new Map();
    this.cacheTimeout = 5 * 60 * 1000; // 5 minutes
    this.pendingRequests = new Map(); // For request deduplication
    this.onUnauthorized = null;
  }

  setUnauthorizedHandler(callback) {
    this.onUnauthorized = callback;
  }

  setToken(token) {
    this.token = token;
    localStorage.setItem('auth_token', token);
  }

  clearToken() {
    this.token = null;
    localStorage.removeItem('auth_token');
    this.cache.clear();
    this.pendingRequests.clear();
  }

  // Clear all cached data (call after updates to ensure fresh data)
  clearCache() {
    this.cache.clear();
    this.pendingRequests.clear();
    // Increment cache buster to force image refresh
    this.cacheBuster = Date.now();
  }

  getCacheBuster() {
    if (!this.cacheBuster) {
      this.cacheBuster = Date.now();
    }
    return this.cacheBuster;
  }

  addCacheBuster(url) {
    if (!url) return url;
    const separator = url.includes('?') ? '&' : '?';
    return `${url}${separator}_cb=${this.getCacheBuster()}`;
  }

  getHeaders() {
    const headers = {
      'Content-Type': 'application/json',
    };
    
    if (this.token) {
      headers['Authorization'] = `Bearer ${this.token}`;
    }
    
    return headers;
  }

  shouldCache(endpoint, method) {
    if (method !== 'GET') return false;
    return false;
  }

  getCachedResponse(endpoint) {
    const cached = this.cache.get(endpoint);
    if (cached && Date.now() - cached.timestamp < this.cacheTimeout) {
      return cached.data;
    }
    return null;
  }

  setCachedResponse(endpoint, data) {
    this.cache.set(endpoint, {
      data,
      timestamp: Date.now()
    });
  }

  async request(endpoint, options = {}) {
    const method = options.method || 'GET';
    const url = `${this.baseUrl}${endpoint}`;

    const requestKey = `${method}:${url}:${JSON.stringify(options.body || {})}`;

    if (this.pendingRequests.has(requestKey)) {
      console.log('Deduplicating request:', requestKey);
      return this.pendingRequests.get(requestKey);
    }

    if (this.shouldCache(endpoint, method)) {
      const cached = this.getCachedResponse(endpoint);
      if (cached) {
        return cached;
      }
    }

    const config = {
      headers: this.getHeaders(),
      ...options
    };

    const requestPromise = (async () => {
      try {
        const response = await fetch(url, config);

        if (response.status === 401) {
          this.clearToken();
          if (this.onUnauthorized) {
            this.onUnauthorized();
          } else {
            window.location.href = '/login';
          }
          const errorData = await response.json().catch(() => ({}));
          throw new Error(errorData.detail || 'Unauthorized. Please log in again.');
        }
        
        if (!response.ok) {
          const errorData = await response.json().catch(() => ({}));
          const message =
            errorData.detail ||
            errorData.error ||
            `HTTP ${response.status}: ${response.statusText}`;
          const error = new Error(message);
          error.status = response.status;
          throw error;
        }
        
        let data = null;
        if (response.status !== 204) {
          data = await response.json();
        }
        
        if (this.shouldCache(endpoint, method)) {
          this.setCachedResponse(endpoint, data);
        }

        return data;
      } finally {
        this.pendingRequests.delete(requestKey);
      }
    })();

    this.pendingRequests.set(requestKey, requestPromise);

    try {
      const result = await requestPromise;
      return result;
    } catch (error) {
      if (error instanceof TypeError && error.message === 'Failed to fetch') {
        const networkError = new Error(
          'Network error: the request did not reach the backend. This usually means the dev server is restarting, the browser request was interrupted, or too many long requests are blocking the connection.'
        );
        networkError.cause = error;
        console.error('API Request failed:', networkError);
        throw networkError;
      }
      console.error('API Request failed:', error);
      throw error;
    }
  }

  // Authentication endpoints
  async loginWithGoogle(idToken) {
    return this.request('/auth/google/', {
      method: 'POST',
      body: JSON.stringify({ id_token: idToken })
    });
  }

  async getCurrentUser() {
    return this.request('/auth/me/');
  }

  // Product endpoints
  async getProducts(params = {}) {
    const apiParams = { ...params };
    if (apiParams.page && apiParams.per_page) {
      apiParams.skip = (apiParams.page - 1) * apiParams.per_page;
      apiParams.limit = apiParams.per_page;
      delete apiParams.page;
      delete apiParams.per_page;
    }
    
    // completed_products is sent as JSON string (like channel_filter)
    // URLSearchParams will handle it properly
    
    const queryString = new URLSearchParams(apiParams).toString();
    const endpoint = `/products/${queryString ? `?${queryString}` : ''}`;
    return this.request(endpoint);
  }

  async getDashboard() {
    return this.request('/products/dashboard');
  }

  async getProduct(id, params = {}) {
    const queryString = new URLSearchParams(params).toString();
    const endpoint = `/products/${id}/${queryString ? `?${queryString}` : ''}`;
    return this.request(endpoint);
  }

  async createProduct(productData) {
    return this.request('/products/', {
      method: 'POST',
      body: JSON.stringify(productData)
    });
  }

  async updateProduct(id, productData) {
    return this.request(`/products/${id}/`, {
      method: 'PUT',
      body: JSON.stringify(productData)
    });
  }

  async deleteProduct(id) {
    return this.request(`/products/${id}/`, {
      method: 'DELETE'
    });
  }

  async enhanceProductDescription(sku, enhancementType = 'plain_text', lang = 'en') {
    const queryString = new URLSearchParams({ 
      enhancement_type: enhancementType,
      lang: lang
    }).toString();
    return this.request(`/products/${sku}/enhance-description/?${queryString}`, {
      method: 'POST'
    });
  }

  async translateWithAI(sku, sourceLanguage, targetLanguage) {
    const queryString = new URLSearchParams({ 
      source_lang: sourceLanguage,
      target_lang: targetLanguage 
    }).toString();
    return this.request(`/products/${sku}/translate/?${queryString}`, {
      method: 'POST'
    });
  }

  async translateProducts(count, targetLang, sourceLang) {
    const queryString = new URLSearchParams({
      count: count,
      target_lang: targetLang,
      source_lang: sourceLang
    }).toString();
    return this.request(`/products/translate?${queryString}`, {
      method: 'POST'
    });
  }

  async getTranslationStatus(taskId) {
    return this.request(`/products/translate/${taskId}`);
  }

  // Barcode management endpoints
  async checkBarcodeDuplicate(barcode) {
    return this.request(`/products/search/barcode/${barcode}/duplicate-check`);
  }

  async updateProductBarcodes(sku, barcodes) {
    return this.request(`/products/${sku}/barcodes/`, {
      method: 'PUT',
      body: JSON.stringify({ barcodes: barcodes })
    });
  }

  // Category management endpoints
  async bindProductCategory(sku) {
    return this.request(`/products/${sku}/bind-category`, {
      method: 'POST',
    });
  }

  async validateCategoryId(categoryId) {
    return this.request(`/products/taxonomy/validate/${categoryId}`);
  }

  async updateProductCategoryManual(sku, categoryId) {
    return this.request(`/products/${sku}/category`, {
      method: 'PUT',
      body: JSON.stringify({ category_id: categoryId })
    });
  }

  async getVatRate(categoryId, country) {
    return this.request(`/products/vat-rate/${categoryId}/${country}/`);
  }

  async getCategories() {
    return this.request('/products/categories');
  }

  async getProductTaxonomyOptions() {
    return this.request('/products/taxonomy/options');
  }

  // Category management endpoints
  async getCategoryManagementCategories(params = {}) {
    const queryString = new URLSearchParams(params).toString();
    const endpoint = `/categories${queryString ? `?${queryString}` : ''}`;
    return this.request(endpoint);
  }

  async updateCategory(categoryId, categoryData) {
    return this.request(`/categories/${categoryId}`, {
      method: 'PUT',
      body: JSON.stringify(categoryData)
    });
  }

  async getMetafields() {
    return this.request('/metafields');
  }

  async getMetafield(metafieldId) {
    return this.request(`/metafields/${encodeURIComponent(metafieldId)}`);
  }

  async createMetafield(payload) {
    return this.request('/metafields', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async updateMetafield(metafieldId, payload) {
    return this.request(`/metafields/${encodeURIComponent(metafieldId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  }

  async deleteMetafield(metafieldId) {
    return this.request(`/metafields/${encodeURIComponent(metafieldId)}`, {
      method: 'DELETE',
    });
  }

  // Image management endpoints
  async uploadProductPrimaryImage(sku, base64Image) {
    return this.request(`/products/${sku}/images/primary/upload/`, {
      method: 'POST',
      body: JSON.stringify({ image: base64Image })
    });
  }

  async uploadProductGalleryImages(sku, base64Images) {
    return this.request(`/products/${sku}/images/gallery/upload/`, {
      method: 'POST',
      body: JSON.stringify({ images: base64Images })
    });
  }

  async deleteProductImages(sku, imageUrls) {
    return this.request(`/products/${sku}/images/`, {
      method: 'DELETE',
      body: JSON.stringify({ image_urls: imageUrls })
    });
  }

  async uploadProductCertificates(sku, files) {
    return this.request(`/products/${sku}/certificates/upload/`, {
      method: 'POST',
      body: JSON.stringify({ files })
    });
  }

  async deleteProductCertificates(sku, fileUrls) {
    return this.request(`/products/${sku}/certificates/`, {
      method: 'DELETE',
      body: JSON.stringify({ file_urls: fileUrls })
    });
  }

  // Shopify endpoints
  async getShopifyProduct(sku, lang = 'en') {
    const queryString = new URLSearchParams({ lang }).toString();
    return this.request(`/products/${sku}/shopify/?${queryString}`);
  }

  async createShopifyProduct(sku, { price, inventoryQuantity, optionValues, productCreate, lang = 'en' }) {
    const queryString = new URLSearchParams({ lang }).toString();
    return this.request(`/products/${sku}/shopify/${queryString ? `?${queryString}` : ''}`, {
      method: 'POST',
      body: JSON.stringify({
        price,
        inventoryQuantity,
        optionValues,
        product_create: productCreate,
      }),
    });
  }

  /**
   * Push product to a sales channel (create or update remote listing; Shopify only for now).
   * Server loads title, price, and copy from stored product + channel settings.
   * @param {string} sku
   * @param {string} channelId
   * @param {string[]|null} channelImageUrls - if provided, overrides stored channel image selection
   */
  async pushProductToChannel(sku, channelId, channelImageUrls = null) {
    return this.request(`/products/${encodeURIComponent(sku)}/${encodeURIComponent(channelId)}/push/`, {
      method: 'POST',
      body: JSON.stringify({ channel_image_urls: channelImageUrls }),
    });
  }

  /**
   * Push product to all configured sales channels (Shopify supported).
   * @param {string} sku
   * @returns {Promise<{ succeed_channel_names: string[], failed_channel_names: string[] }>}
   */
  async pushProductToAllChannels(sku) {
    return this.request(`/products/${encodeURIComponent(sku)}/push/`, {
      method: 'POST',
    });
  }

  /**
   * Push product + selected connected variants as one Shopify product with native variants.
   * Gets/creates the backing product_families record automatically — no separate family UI.
   * @param {string} sku
   * @param {string} channelId
   * @param {string[]} memberSkus - connected variant SKUs to include alongside `sku`
   * @param {Object.<string, string[]>} [memberImageUrls] - sku -> chosen image URLs (a variant
   *   can carry more than one image), overrides the default (first image only) for that member
   */
  async pushProductAsFamilyToChannel(sku, channelId, memberSkus = [], memberImageUrls = {}) {
    return this.request(`/products/${encodeURIComponent(sku)}/${encodeURIComponent(channelId)}/push-family/`, {
      method: 'POST',
      body: JSON.stringify({ member_skus: memberSkus, member_image_urls: memberImageUrls }),
    });
  }

  async getProductFamilies() {
    return this.request('/product-families');
  }

  async getProductFamily(familyId) {
    return this.request(`/product-families/${encodeURIComponent(familyId)}`);
  }

  async updateProductFamily(familyId, familyData) {
    return this.request(`/product-families/${encodeURIComponent(familyId)}`, {
      method: 'PATCH',
      body: JSON.stringify(familyData),
    });
  }

  async deleteProductFamily(familyId) {
    return this.request(`/product-families/${encodeURIComponent(familyId)}`, {
      method: 'DELETE',
    });
  }

  async addProductFamilyMember(familyId, sku) {
    return this.request(`/product-families/${encodeURIComponent(familyId)}/members/${encodeURIComponent(sku)}`, {
      method: 'POST',
    });
  }

  async removeProductFamilyMember(familyId, sku) {
    return this.request(`/product-families/${encodeURIComponent(familyId)}/members/${encodeURIComponent(sku)}`, {
      method: 'DELETE',
    });
  }

  async combineProductsIntoFamily(primarySku, memberSkus = []) {
    return this.request('/product-families/combine', {
      method: 'POST',
      body: JSON.stringify({ primary_sku: primarySku, member_skus: memberSkus }),
    });
  }

  // User management endpoints
  async getUserRoles() {
    return this.request('/users/roles');
  }

  async getUsers(params = {}) {
    const queryString = new URLSearchParams(params).toString();
    const endpoint = `/users/${queryString ? `?${queryString}` : ''}`;
    return this.request(endpoint);
  }

  async getUser(id) {
    return this.request(`/users/${id}/`);
  }

  async createUser(userData) {
    return this.request('/users/', {
      method: 'POST',
      body: JSON.stringify(userData)
    });
  }

  async updateUser(id, userData) {
    return this.request(`/users/${id}/`, {
      method: 'PUT',
      body: JSON.stringify(userData)
    });
  }

  async deleteUser(id) {
    return this.request(`/users/${id}/`, {
      method: 'DELETE'
    });
  }

  // User profile endpoints
  async getMyProfile() {
    return this.request('/users/profile/me/');
  }

  async updateMyProfile(userData) {
    return this.request('/users/profile/me/', {
      method: 'PUT',
      body: JSON.stringify(userData)
    });
  }

  async getUserStats() {
    return this.request('/users/stats');
  }

  // Configuration endpoints
  async getConfig() {
    return this.request('/config/');
  }

  async updateConfig(configData) {
    return this.request('/config/', {
      method: 'PUT',
      body: JSON.stringify(configData)
    });
  }

  async getColumnConfig() {
    return this.request('/config/columns/');
  }

  async updateColumnConfig(columns) {
    return this.request('/config/columns/', {
      method: 'PUT',
      body: JSON.stringify(columns)
    });
  }

  async getAvailableFilters() {
    return this.request('/config/filters/');
  }

  // Settings endpoints
  async getSettings() {
    return this.request('/settings/');
  }

  async updateSettings(settingsData) {
    return this.request('/settings/', {
      method: 'PUT',
      body: JSON.stringify(settingsData)
    });
  }

  async getUserPreferences() {
    return this.request('/settings/preferences/');
  }

  async updateUserPreferences(preferences) {
    return this.request('/settings/preferences/', {
      method: 'PUT',
      body: JSON.stringify(preferences)
    });
  }

  async changeLanguage(language) {
    return this.request('/settings/language', {
      method: 'POST',
      body: JSON.stringify({ language })
    });
  }

  async getSupportedLanguages() {
    return this.request('/settings/supported-languages');
  }

  // Update supported languages (Admin only)
  async updateSupportedLanguages(languagesData) {
    return this.request('/settings/supported-languages', {
      method: 'PUT',
      body: JSON.stringify(languagesData)
    });
  }

  async resetUserSettings() {
    return this.request('/settings/', {
      method: 'DELETE'
    });
  }

  /** Super-admin: Redis application cache stats */
  async getApplicationCacheStats() {
    return this.request('/settings/cache-stats');
  }

  /** Super-admin: clear Redis application cache */
  async clearApplicationCache() {
    return this.request('/settings/clear-cache');
  }

  /** Super-admin: sync all cache from Firebase into Redis */
  async syncAllApplicationCache() {
    return this.request('/settings/sync-all-cache');
  }

  async exportUserSettings() {
    return this.request('/settings/export');
  }

  // External access endpoints
  async getExternalAccessKeys() {
    return this.request('/external-access/keys');
  }

  async createExternalAccessKey(payload) {
    return this.request('/external-access/keys', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  }

  async updateExternalAccessKey(keyId, payload) {
    return this.request(`/external-access/keys/${keyId}`, {
      method: 'PUT',
      body: JSON.stringify(payload)
    });
  }

  async deleteExternalAccessKey(keyId) {
    return this.request(`/external-access/keys/${keyId}`, {
      method: 'DELETE'
    });
  }

  async recreateExternalAccessKey(keyId) {
    return this.request(`/external-access/keys/${keyId}/recreate`, {
      method: 'POST'
    });
  }

  // Brand management endpoints
  async getBrands(params = {}) {
    const queryString = new URLSearchParams(params).toString();
    const endpoint = `/brands${queryString ? `?${queryString}` : ''}`;
    return this.request(endpoint);
  }

  async getBrand(id) {
    return this.request(`/brands/${id}`);
  }

  async createBrand(brandData) {
    return this.request('/brands', {
      method: 'POST',
      body: JSON.stringify(brandData)
    });
  }

  async updateBrand(id, brandData) {
    return this.request(`/brands/${id}`, {
      method: 'PUT',
      body: JSON.stringify(brandData)
    });
  }

  async deleteBrand(id) {
    return this.request(`/brands/${id}`, {
      method: 'DELETE'
    });
  }

  async getBrandProducts(id) {
    return this.request(`/brands/${id}/products`);
  }

  // Channel management endpoints
  async getChannels(params = {}) {
    const queryString = new URLSearchParams(params).toString();
    const endpoint = `/channels${queryString ? `?${queryString}` : ''}`;
    return this.request(endpoint);
  }

  async getChannel(id) {
    return this.request(`/channels/${id}`);
  }

  async createChannel(channelData) {
    return this.request('/channels', {
      method: 'POST',
      body: JSON.stringify(channelData)
    });
  }

  async updateChannel(id, channelData) {
    return this.request(`/channels/${id}`, {
      method: 'PUT',
      body: JSON.stringify(channelData)
    });
  }

  async deleteChannel(id) {
    return this.request(`/channels/${id}`, {
      method: 'DELETE'
    });
  }

  async getCommissionCategories() {
    return this.request('/channels/commision-categories/');
  }

  async getChannelExportData() {
    return this.request('/channels/export-data');
  }

  async getBrandExportData() {
    return this.request('/brands/export-data');
  }

  async getProductsByChannels(channelIds = []) {
    const ids = channelIds.join(',');
    return this.request(`/channels/export-products-by-channels?channel_ids=${encodeURIComponent(ids)}`);
  }

  /**
   * PIM vs marketplace diff for one channel (marketplace side stub until channel API exists).
   * @param {string} channelId
   * @param {{ diff_products_limit?: number }} [params]
   */
  async getChannelProductsDiff(channelId, params = {}) {
    const q = new URLSearchParams();
    if (params.diff_products_limit != null) {
      q.set('diff_products_limit', String(params.diff_products_limit));
    }
    const qs = q.toString();
    return this.request(`/channels/${channelId}/diff${qs ? `?${qs}` : ''}`);
  }

  // Pack management endpoints
  async getPacks(params = {}) {
    const queryString = new URLSearchParams(params).toString();
    const endpoint = `/packs${queryString ? `?${queryString}` : ''}`;
    return this.request(endpoint);
  }

  async getPack(id) {
    return this.request(`/packs/${id}`);
  }

  async createPack(packData) {
    return this.request('/packs', {
      method: 'POST',
      body: JSON.stringify(packData)
    });
  }

  async updatePack(id, packData) {
    return this.request(`/packs/${id}`, {
      method: 'PUT',
      body: JSON.stringify(packData)
    });
  }

  async deletePack(id) {
    return this.request(`/packs/${id}`, {
      method: 'DELETE'
    });
  }

  // Blog management endpoints
  async getBlogs() {
    return this.request('/blogs');
  }

  async getBlog(id) {
    return this.request(`/blogs/${id}`);
  }

  async createBlog(blogData) {
    return this.request('/blogs', {
      method: 'POST',
      body: JSON.stringify(blogData)
    });
  }

  async updateBlog(id, blogData) {
    return this.request(`/blogs/${id}`, {
      method: 'PUT',
      body: JSON.stringify(blogData)
    });
  }

  async deleteBlog(id) {
    return this.request(`/blogs/${id}`, {
      method: 'DELETE'
    });
  }

  async translateBlog(id, payload) {
    return this.request(`/blogs/${id}/translate`, {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  }

  async syncBlog(id, payload) {
    return this.request(`/blogs/${id}/sync`, {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  }

  // Image management endpoints
  async getImages() {
    return this.request('/images');
  }

  async getImageByUrl(imageUrl) {
    const queryString = new URLSearchParams({ image_url: imageUrl }).toString();
    return this.request(`/images/actions/by-url?${queryString}`);
  }

  async syncFirebaseAndShopify() {
    return this.request('/images/update-firebase-images', {
      method: 'GET'
    });
  }

  async createImage(imageData) {
    return this.request('/images', {
      method: 'POST',
      body: JSON.stringify(imageData)
    });
  }

  async generateAiPreview(provider, payload) {
    return this.request(`/images/ai-preview/${provider}`, {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  }

  async getAISourceBase64(imageUrl) {
    return this.request('/images/ai-source-base64', {
      method: 'POST',
      body: JSON.stringify({ image_url: imageUrl })
    });
  }

  async saveAiImage(imageData) {
    return this.request('/images/ai-save', {
      method: 'POST',
      body: JSON.stringify(imageData)
    });
  }

  async analyzeLogisticsImages(imageUrls, productSku = null) {
    return this.request('/images/ai-analyze-logistics', {
      method: 'POST',
      body: JSON.stringify({ image_urls: imageUrls, product_sku: productSku })
    })
  }

  async getLogisticsAnalysis(sku) {
    return this.request(`/images/ai-analyze-logistics/${encodeURIComponent(sku)}`)
  }

  async createAiImageJob(payload) {
    return this.request('/images/ai-jobs', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  }

  async getAiImageJobs(params = {}) {
    const queryString = new URLSearchParams(params).toString();
    return this.request(`/images/ai-jobs${queryString ? `?${queryString}` : ''}`);
  }

  async getAiImageJob(jobId) {
    return this.request(`/images/ai-jobs/${jobId}`);
  }

  async processDueAiImageJobs() {
    return this.request('/images/ai-jobs/process-due', {
      method: 'POST'
    });
  }

  async selectAiImageJobResult(jobId, payload) {
    return this.request(`/images/ai-jobs/${jobId}/select`, {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  }

  async cancelAiImageJob(jobId) {
    return this.request(`/images/ai-jobs/${jobId}/cancel`, {
      method: 'POST'
    });
  }

  async rejectAiImageJobResult(jobId, resultId) {
    return this.request(`/images/ai-jobs/${jobId}/results/${resultId}/reject`, {
      method: 'POST'
    });
  }

  async deleteAiImageJob(jobId) {
    return this.request(`/images/ai-jobs/${jobId}`, {
      method: 'DELETE'
    });
  }

  async downloadAiResult(resultId) {
    const headers = this.getHeaders()
    const response = await fetch(`${this.baseURL}/images/ai-jobs/results/${resultId}/download`, { headers })
    if (!response.ok) throw new Error('Download failed')
    return response.blob()
  }

  async uploadShopifyMetafieldFile({ image, filename, lang }) {
    return this.request('/images/shopify-metafield-file', {
      method: 'POST',
      body: JSON.stringify({
        image,
        filename: filename || 'metafield.png',
        lang: lang || undefined,
      }),
    });
  }

  async updateImage(id, imageData) {
    return this.request(`/images/${id}`, {
      method: 'PUT',
      body: JSON.stringify(imageData)
    });
  }

  async updateImageByUrl(imageData) {
    return this.request('/images/actions/rename-by-url', {
      method: 'PUT',
      body: JSON.stringify(imageData)
    });
  }

  async getImageRenameSyncStatus(taskId) {
    return this.request(`/images/actions/rename-by-url/${taskId}`);
  }

  async deleteImage(id) {
    return this.request(`/images/${id}`, {
      method: 'DELETE'
    });
  }

  async healthCheck() {
    return this.request('/health/');
  }
}

const apiClient = new ApiClient();
export default apiClient;

