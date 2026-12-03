"""
Application Constants

This module contains all application-wide constants and configuration values.
"""

# File Upload Limits
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_IMAGES_PER_UPLOAD = 10
MAX_BASE64_SIZE_BYTES = MAX_FILE_SIZE_BYTES * 2  # Base64 encoding increases size by ~33%

# Allowed Image Content Types
ALLOWED_IMAGE_TYPES = {
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/gif",
    "image/webp",
    "image/svg+xml",
}

# Stock Thresholds
LOW_STOCK_THRESHOLD = 10
OUT_OF_STOCK_THRESHOLD = 0

# Pagination Limits
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 1000
MAX_PRODUCTS_PER_QUERY = 500

# SKU Validation
MIN_SKU_LENGTH = 3
MAX_SKU_LENGTH = 50

# String Length Limits
MAX_TITLE_LENGTH = 200
MAX_DESCRIPTION_LENGTH = 2000
MAX_BARCODE_LENGTH = 50

# Image Dimensions (pixels)
MAX_IMAGE_WIDTH = 5000
MAX_IMAGE_HEIGHT = 5000
MIN_IMAGE_WIDTH = 50
MIN_IMAGE_HEIGHT = 50

SHOPIFY_PRODUCT_QUERY_TEMPLATE = """
query ProductBySku($skuQuery: String!) {
  productVariants(first: 1, query: $skuQuery) {
    nodes {
      id
      sku
      title
      barcode
      price
      inventoryQuantity
      inventoryItem {
        id
      }
      product {
        id
        title
        metafields(first: 100, namespace:"custom") {
          nodes {
            key
            value
          }
        }

        variants(first: 50) {
          nodes {
            id
            sku
          }
        }
      }
    }
  }
}
"""

SHOPIFY_PRODUCTS_PAGINATED_QUERY = """
query ProductsPaginated($first: Int!, $after: String) {
  products(first: $first, after: $after) {
    nodes {
      id
      title
      metafields(first: 100, namespace: "custom") {
        nodes {
          id
          key
          value
        }
      }
    }
    pageInfo {
      hasNextPage
      endCursor
    }
  }
}"""

SHOPIFY_VARIANT_SKUS_QUERY = """
query VariantSkus($first: Int!, $after: String) {
  productVariants(first: $first, after: $after) {
    nodes {
      sku
    }
    pageInfo {
      hasNextPage
      endCursor
    }
  }
}"""

SHOPIFY_METAFIELD_DEFINITIONS_QUERY = """
query ProductMetafieldDefinitions($first: Int!, $after: String) {
  metafieldDefinitions(
    first: $first,
    after: $after,
    ownerType: PRODUCT,
    namespace: "custom"
  ) {
    nodes {
      id
      name
      namespace
      key
      description
      type {
        name
      }
      validations {
        name
        value
      }
      constraints {
        key
        values(first: 250) {
          nodes {
            value
          }
        }
      }
    }
    pageInfo {
      hasNextPage
      endCursor
    }
  }
}
"""

SHOPIFY_METAFIELD_DEFINITION_CREATE_MUTATION = """
mutation CreateMetafieldDefinition($definition: MetafieldDefinitionInput!) {
  metafieldDefinitionCreate(definition: $definition) {
    createdDefinition {
      id
      name
      namespace
      key
    }
    userErrors {
      field
      message
      code
    }
  }
}
"""

SHOPIFY_METAFIELD_DEFINITION_UPDATE_MUTATION = """
mutation UpdateMetafieldDefinition($definition: MetafieldDefinitionUpdateInput!) {
  metafieldDefinitionUpdate(definition: $definition) {
    updatedDefinition {
      id
      name
      namespace
      key
    }
    userErrors {
      field
      message
      code
    }
  }
}
"""

SHOPIFY_METAFIELD_DEFINITION_DELETE_MUTATION = """
mutation DeleteMetafieldDefinition($id: ID!, $deleteAllAssociatedMetafields: Boolean!) {
  metafieldDefinitionDelete(
    id: $id,
    deleteAllAssociatedMetafields: $deleteAllAssociatedMetafields
  ) {
    deletedDefinitionId
    userErrors {
      field
      message
      code
    }
  }
}
"""

SHOPIFY_PRODUCT_CREATE_TEMPLATE = """
mutation CreateProduct($input: ProductInput!) {
  productCreate(input: $input) {
    product {
      id
      title
      descriptionHtml
      vendor
      options {
        id
        name
        values
      }
      variants(first: 50) {
        nodes { id title sku price
          inventoryItem {
            id
          }
          selectedOptions { name value }
        }
      }
    }
    userErrors {
      field
      message
    }
  }
}
"""

SHOPIFY_PRODUCT_VARIANT_CREATE_TEMPLATE = """
mutation BulkCreateVariants($productId: ID!, $variants: [ProductVariantsBulkInput!]!) {
  productVariantsBulkCreate(productId: $productId, variants: $variants) {
    product {
      id
      variants(first: 50) {
        nodes {
          id
          price
          barcode
          inventoryItem { id sku }
          selectedOptions { name value }
        }
      }
    }
    userErrors { field message }
  }
}
"""

SHOPIFY_PRODUCT_UPDATE_TEMPLATE = """
mutation UpdateProduct($product: ProductInput!) {
  productUpdate(input: $product) {
    product {
      id
      title
      vendor
      metafields(first: 100, namespace: "custom") {
        nodes {
          key
          value
        }
      }
    }
    userErrors { field message }
  }
}
"""

SHOPIFY_PRODUCT_MEDIA_QUERY = """
query ProductMedia($productId: ID!) {
  product(id: $productId) {
    media(first: 250) {
      nodes {
        id
        status
        mediaContentType
        ... on MediaImage {
          image {
            url
          }
        }
      }
    }
  }
}
"""

SHOPIFY_PRODUCT_MEDIA_CREATE_MUTATION = """
mutation ProductCreateMedia($productId: ID!, $media: [CreateMediaInput!]!) {
  productCreateMedia(productId: $productId, media: $media) {
    media {
      id
      alt
      mediaContentType
      status
      ... on MediaImage {
        image {
          url
        }
      }
    }
    mediaUserErrors {
      field
      message
      code
    }
  }
}
"""

SHOPIFY_PRODUCT_MEDIA_DELETE_MUTATION = """
mutation ProductDeleteMedia($productId: ID!, $mediaIds: [ID!]!) {
  productDeleteMedia(productId: $productId, mediaIds: $mediaIds) {
    deletedMediaIds
    mediaUserErrors {
      field
      message
      code
    }
  }
}
"""

SHOPIFY_PRODUCT_VARIANT_UPDATE_TEMPLATE = """
mutation productVariantsBulkUpdate($productId: ID!, $variants: [ProductVariantsBulkInput!]!) {
  productVariantsBulkUpdate(productId: $productId, variants: $variants) {
    product { id }
    productVariants {
      id
      title
      price
      compareAtPrice
      selectedOptions {
        name
        value
      }
    }
    userErrors { field message }
  }
}
"""

# A Shopify variant holds only one attached media at a time; productVariantsBulkUpdate's
# mediaId field replaces it on every call, so append/detach are used instead.
SHOPIFY_PRODUCT_VARIANT_APPEND_MEDIA_TEMPLATE = """
mutation productVariantAppendMedia(
  $productId: ID!
  $variantMedia: [ProductVariantAppendMediaInput!]!
) {
  productVariantAppendMedia(productId: $productId, variantMedia: $variantMedia) {
    productVariants { id }
    userErrors { field message }
  }
}
"""

SHOPIFY_PRODUCT_VARIANT_DETACH_MEDIA_TEMPLATE = """
mutation productVariantDetachMedia(
  $productId: ID!
  $variantMedia: [ProductVariantDetachMediaInput!]!
) {
  productVariantDetachMedia(productId: $productId, variantMedia: $variantMedia) {
    productVariants { id }
    userErrors { field message }
  }
}
"""

SHOPIFY_PRODUCT_VARIANT_MEDIA_QUERY = """
query ProductVariantMedia($id: ID!) {
  productVariant(id: $id) {
    id
    media(first: 20) {
      nodes { id }
    }
  }
}
"""

SHOPIFY_PRODUCT_VARIANT_SKU_UPDATE_TEMPLATE = """
mutation inventoryItemUpdate($id: ID!, $input: InventoryItemInput!) {
  inventoryItemUpdate(id: $id, input: $input) {
    inventoryItem {
      id
      sku
    }
    userErrors {
      field
      message
    }
  }
}
"""

SHOPIFY_INVENTORY_ITEM_TRACK_TEMPLATE = """
mutation inventoryItemSetTracked($id: ID!, $input: InventoryItemInput!) {
  inventoryItemUpdate(id: $id, input: $input) {
    inventoryItem {
      id
      tracked
    }
    userErrors {
      field
      message
    }
  }
}
"""

SHOPIFY_INVENTORY_ACTIVATE_TEMPLATE = """
mutation inventoryActivate($inventoryItemId: ID!, $locationId: ID!) {
  inventoryActivate(inventoryItemId: $inventoryItemId, locationId: $locationId) {
    inventoryLevel {
      id
      quantities(names: ["available"]) {
        name
        quantity
      }
    }
    userErrors {
      field
      message
    }
  }
}
"""

SHOPIFY_INVENTORY_SET_QUANTITIES_TEMPLATE = """
mutation SetInventoryQuantity($input: InventorySetQuantitiesInput!) {
  inventorySetQuantities(input: $input) {
    inventoryAdjustmentGroup {
      reason
    }
    userErrors {
      field
      message
    }
  }
}
"""

SHOPIFY_GET_VARIANT_BY_ID_TEMPLATE = """
query GetVariantById($id: ID!) {
  productVariant(id: $id) {
    id
    title
    displayName
    sku
    barcode
    price
    compareAtPrice
    selectedOptions { name value }
    product { id }
    inventoryItem { id tracked }
  }
}
"""

SHOPIFY_BLOG_CREATE_MUTATION = """
mutation CreateBlog($blog: BlogCreateInput!) {
  blogCreate(blog: $blog) {
    blog {
      id
      title
      handle
    }
    userErrors {
      field
      message
    }
  }
}
"""

SHOPIFY_ARTICLE_CREATE_MUTATION = """
mutation CreateArticle($article: ArticleCreateInput!) {
  articleCreate(article: $article) {
    article {
      id
      title
      handle
    }
    userErrors {
      field
      message
    }
  }
}
"""

SHOPIFY_ARTICLE_UPDATE_MUTATION = """
mutation UpdateArticle($id: ID!, $article: ArticleUpdateInput!) {
  articleUpdate(id: $id, article: $article) {
    article {
      id
      title
      handle
    }
    userErrors {
      field
      message
    }
  }
}
"""

SHOPIFY_ARTICLE_DELETE_MUTATION = """
mutation DeleteArticle($id: ID!) {
  articleDelete(id: $id) {
    deletedArticleId
    userErrors {
      field
      message
    }
  }
}
"""

SHOPIFY_COLLECTION_BY_HANDLE_QUERY = """
query CollectionByHandle($query: String!) {
  collections(first: 1, query: $query) {
    nodes {
      id
      title
      handle
    }
  }
}
"""

SHOPIFY_COLLECTION_CREATE_MUTATION = """
mutation CreateCollection($input: CollectionInput!) {
  collectionCreate(input: $input) {
    collection {
      id
      title
      handle
    }
    userErrors {
      field
      message
    }
  }
}
"""

SHOPIFY_COLLECTION_UPDATE_MUTATION = """
mutation UpdateCollection($input: CollectionInput!) {
  collectionUpdate(input: $input) {
    collection {
      id
      title
      handle
    }
    userErrors {
      field
      message
    }
  }
}
"""

SHOPIFY_COLLECTION_ADD_PRODUCTS_MUTATION = """
mutation AddProductsToCollection($id: ID!, $productIds: [ID!]!) {
  collectionAddProducts(id: $id, productIds: $productIds) {
    collection {
      id
      title
      handle
    }
    userErrors {
      field
      message
    }
  }
}
"""

SHOPIFY_IMAGE_STAGE_UPLOAD_TEMPLATE = """
mutation stagedUploadsCreate($input: [StagedUploadInput!]!) {
  stagedUploadsCreate(input: $input) {
    stagedTargets {
      url
      resourceUrl
      parameters { name value }
    }
    userErrors { field message }
  }
}
"""

SHOPIFY_FILE_CREATE_QUERY_TEMPLATE = """
mutation fileCreate($files: [FileCreateInput!]!) {
  fileCreate(files: $files) {
    files {
      id
      fileStatus
      alt
      ... on MediaImage {
        image {
          url
          width
          height
        }
      }
    }
    userErrors { field message }
  }
}
"""

SHOPIFY_IMAGE_UPDATE_QUERY_TEMPLATE = """
mutation fileUpdate($files: [FileUpdateInput!]!) {
  fileUpdate(files: $files) {
    files {
      id
      alt
      ... on MediaImage {
        image {
          url
        }
      }
    }
    userErrors {
      field
      message
    }
  }
}
"""

SHOPIFY_IMAGE_BY_ID_QUERY_TEMPLATE = """
query ImageById($id: ID!) {
  node(id: $id) {
    ... on MediaImage {
      id
      alt
      image {
        url
        width
        height
      }
    }
  }
}
"""

SHOPIFY_IMAGE_DELETE_QUERY_TEMPLATE = """
mutation fileDelete($ids: [ID!]!) {
  fileDelete(fileIds: $ids) {
    deletedFileIds
    userErrors { field message }
  }
}
"""

SHOPIFY_IMAGE_GET_QUERY_TEMPLATE = """
query ImagesFromCDN($first: Int!, $after: String) {
  files(
    first: $first
    after: $after
    sortKey: CREATED_AT
    reverse: true
    query: "media_type:image"
  ) {
    pageInfo { hasNextPage endCursor }
    nodes {
      id
      createdAt
      alt
      fileStatus
      ... on MediaImage {
        image {
          url
          width
          height
        }
      }
    }
  }
}
"""

SHOPIFY_IMAGE_BY_ID_QUERY_TEMPLATE = """
query ImageById($id: ID!) {
  node(id: $id) {
    ... on MediaImage {
      id
      image {
        url
      }
    }
  }
}
"""

# Shopify metafield definition `type` values (Admin API / definitions).
# https://shopify.dev/docs/apps/build/metafields/list-of-data-types
SHOPIFY_METAFIELD_DEFINITION_TYPES = frozenset(
    {
        # Basic
        "single_line_text_field",
        "multi_line_text_field",
        "rich_text_field",
        "url",
        "boolean",
        "number_integer",
        "number_decimal",
        "date",
        "date_time",
        "color",
        "id",
        "json",
        "link",
        "money",
        "dimension",
        "volume",
        "weight",
        "rating",
        # Reference
        "product_reference",
        "variant_reference",
        "collection_reference",
        "article_reference",
        "page_reference",
        "file_reference",
        "metaobject_reference",
        "mixed_reference",
        "customer_reference",
        "company_reference",
        "product_taxonomy_value_reference",
        # List
        "list.single_line_text_field",
        "list.url",
        "list.color",
        "list.date",
        "list.date_time",
        "list.number_integer",
        "list.number_decimal",
        "list.dimension",
        "list.volume",
        "list.weight",
        "list.rating",
        "list.id",
        "list.link",
        "list.product_reference",
        "list.variant_reference",
        "list.collection_reference",
        "list.article_reference",
        "list.page_reference",
        "list.file_reference",
        "list.metaobject_reference",
        "list.mixed_reference",
        "list.customer_reference",
        "list.product_taxonomy_value_reference",
    }
)

SHOPIFY_EAV_METAOBJECT_DEFINITIONS_PREFLIGHT_QUERY = """
query EavMetaobjectDefinitionsPreflight($first: Int!) {
  metaobjectDefinitions(first: $first) {
    nodes {
      id
      name
      type
      fieldDefinitions {
        key
        name
        type { name }
      }
      access { admin storefront }
      capabilities { publishable { enabled } }
    }
  }
}
"""

SHOPIFY_EAV_METAOBJECT_DEFINITION_CREATE_MUTATION = """
mutation EavMetaobjectDefinitionCreate($definition: MetaobjectDefinitionCreateInput!) {
  metaobjectDefinitionCreate(definition: $definition) {
    metaobjectDefinition {
      id
      name
      type
    }
    userErrors {
      field
      message
      code
    }
  }
}
"""

SHOPIFY_EAV_PRODUCT_METAFIELD_DEFINITIONS_PREFLIGHT_QUERY = """
query EavProductMetafieldDefinitionsPreflight(
  $first: Int!, $ownerType: MetafieldOwnerType!, $after: String
) {
  metafieldDefinitions(first: $first, ownerType: $ownerType, after: $after) {
    nodes {
      id
      name
      namespace
      key
      type { name }
      validations { name value }
    }
    pageInfo {
      hasNextPage
      endCursor
    }
  }
}
"""

SHOPIFY_EAV_METAOBJECT_BY_HANDLE_QUERY = """
query EavMetaobjectByHandle($handle: MetaobjectHandleInput!) {
  metaobjectByHandle(handle: $handle) {
    id
    handle
    fields { key value }
  }
}
"""

SHOPIFY_EAV_METAOBJECT_ENTRY_CREATE_MUTATION = """
mutation CreateEAVMetaobjectEntry($metaobject: MetaobjectCreateInput!) {
  metaobjectCreate(metaobject: $metaobject) {
    metaobject {
      id
      handle
      fields {
        key
        value
      }
      capabilities { publishable { status } }
    }
    userErrors {
      field
      message
    }
  }
}
"""

SHOPIFY_EAV_METAOBJECT_ENTRY_UPDATE_MUTATION = """
mutation UpdateEAVMetaobjectEntry($id: ID!, $metaobject: MetaobjectUpdateInput!) {
  metaobjectUpdate(id: $id, metaobject: $metaobject) {
    metaobject {
      id
      handle
      fields {
        key
        value
      }
      capabilities { publishable { status } }
    }
    userErrors {
      field
      message
    }
  }
}
"""

SHOPIFY_METAFIELDS_SET_MUTATION = """
mutation MetafieldsSet($metafields: [MetafieldsSetInput!]!) {
  metafieldsSet(metafields: $metafields) {
    metafields {
      key
      namespace
      value
    }
    userErrors { field message code }
  }
}
"""

SHOPIFY_EAV_METAOBJECT_DEFINITION_UPDATE_MUTATION = """
mutation EavMetaobjectDefinitionUpdate($id: ID!, $definition: MetaobjectDefinitionUpdateInput!) {
  metaobjectDefinitionUpdate(id: $id, definition: $definition) {
    metaobjectDefinition {
      id
      name
      type
      access { admin storefront }
      capabilities { publishable { enabled } }
    }
    userErrors { field message code }
  }
}
"""

SHOPIFY_EAV_METAFIELD_DEFINITION_CREATE_MUTATION = """
mutation EavMetafieldDefinitionCreate($definition: MetafieldDefinitionInput!) {
  metafieldDefinitionCreate(definition: $definition) {
    createdDefinition {
      id
      name
      namespace
      key
      type { name }
    }
    userErrors { field message code }
  }
}
"""

SHOPIFY_EAV_METAFIELD_DEFINITION_DELETE_MUTATION = """
mutation EavMetafieldDefinitionDelete($id: ID!, $deleteAllAssociatedMetafields: Boolean!) {
  metafieldDefinitionDelete(
    id: $id, deleteAllAssociatedMetafields: $deleteAllAssociatedMetafields
  ) {
    deletedDefinitionId
    userErrors { field message code }
  }
}
"""

SHOPIFY_EAV_METAOBJECTS_BY_GIDS_QUERY = """
query EavMetaobjectsByGids($ids: [ID!]!) {
  nodes(ids: $ids) {
    ... on Metaobject {
      id
      type
      definition { id type }
    }
  }
}
"""

SHOPIFY_PRODUCT_DELETE_QUERY_TEMPLATE = """
mutation productDelete($id: ID!) {
  productDelete(input: {id: $id}) {
    deletedProductId
    userErrors { field message }
  }
}
"""

SHOPIFY_PRODUCT_VARIANT_DELETE_QUERY_TEMPLATE = """
mutation productVariantsBulkDelete($productId: ID!, $variantIds: [ID!]!) {
  productVariantsBulkDelete(productId: $productId, variantsIds: $variantIds) {
    product {
      id
      variants(first: 10) {
        nodes {
          id
          title
        }
      }
    }
    userErrors { field message }
  }
}
"""

SHOPIFY_GET_SHOP_PUBLICATIONS_TEMPLATE = """
query publications {
  publications(first: 50) {
    edges {
      node {
        id
      }
    }
  }
}
"""

SHOPIFY_PUBLISH_PRODUCT_MUTATION = """
mutation PublishProductToMultiplePublications(
  $productId: ID!
  $inputs: [PublicationInput!]!
) {
  publishablePublish(id: $productId, input: $inputs) {
    publishable {
      ... on Product {
        id
        title
        availablePublicationsCount {
          count
        }
      }
    }
    userErrors {
      field
      message
    }
  }
}
"""
