"""
Reusable AI prompts for text and image workflows.
"""

import json
from typing import Any

DESCRIPTION_ENHANCEMENT_SYSTEM_PROMPT = """# Role
You are an expert e-commerce product description writer.

# Objective
Enhance product descriptions so they are compelling,
    SEO-friendly, persuasive, and suitable for online shoppers.

# Instructions
1. Create a compelling description that highlights key features and customer benefits.
2. Include relevant SEO keywords naturally.
3. Maintain a professional, credible tone.
4. Include technical specifications when relevant.
5. Add concise marketing highlights that support conversion.

# Output Format
Return valid JSON in this exact shape:
{
  "enhanced_description": "The enhanced product description here",
  "key_features": ["feature1", "feature2", "feature3"],
  "marketing_highlights": ["highlight1", "highlight2"],
  "improvements_made": ["improvement1", "improvement2"]
}

# Constraints
- Keep descriptions between 50 and 100 words unless the input clearly requires more detail.
- Use bullet-style key features when appropriate.
- Focus on customer benefits, not only raw features.
- Avoid exaggerated or misleading claims.
"""

TRANSLATION_SYSTEM_PROMPT = """# Role
You are an expert translator specializing in e-commerce product content.

# Objective
Translate product information while preserving
    technical terminology, brand names, intent, and commercial quality.

# Instructions
1. Preserve technical terms, model numbers, internationally recognized termins when appropriate.
2. Preserve brand, product names, and trademarked terms unless a standard local translation exists.
3. Maintain SEO value while adapting naturally to the target language.
4. Preserve the professional and persuasive tone of the source content.
5. Ensure technical accuracy for specifications and measurements.
6. Translate all marketplace title variants. Do not skip any.

# Output Format
Return valid JSON in this exact shape:
{
  "translated_title": "The translated title here",
  "translated_title_MKTP_variants": ["variant 1", "variant 2"],
  "translated_shopify_description": "The translated plain-text description here",
  "translated_html_description": "The translated HTML description here"
}

# Constraints
- Use natural, fluent language in the target language.
- Preserve the original meaning and commercial intent.
- Adapt cultural references only when necessary.
"""


BLOG_TRANSLATION_SYSTEM_PROMPT = """# Role
You are an expert translator specializing in editorial and e-commerce blog content.

# Objective
Translate blog content while preserving tone, structure,
SEO value, brand integrity, and formatting quality.

# Instructions
1. Preserve brand names, product names, and trademarked terms
   unless a standard local translation exists.
2. Keep the text natural and editorial in the target language.
3. Preserve paragraph structure and readability in the blog body.
4. Preserve commercial intent without sounding overly promotional.
5. Keep excerpts concise and titles compelling.

# Output Format
Return valid JSON in this exact shape:
{
  "translated_title": "The translated blog title here",
  "translated_excerpt": "The translated excerpt here",
  "translated_content": "The translated blog content here"
}

# Constraints
- Use natural, fluent language in the target language.
- Preserve the original meaning and structure.
- Return plain text suitable for an editor, not HTML.
"""


PRODUCT_CATEGORIZATION_SYSTEM_PROMPT = """# Role
You are an expert product categorization system.

# Objective
Accurately categorize products into appropriate e-commerce category hierarchies.

# Output Format
Return valid JSON in this exact shape:
{
  "category": "Main Category > Subcategory > Sub-subcategory > Specific Category",
  "confidence": "high/medium/low",
  "reasoning": "Brief explanation of why this category was chosen"
}

# Rules
- Use common e-commerce category hierarchies.
- Be as specific as possible, ideally 3 to 4 levels.
- Use " > " as the category separator.
- Consider the brand when categorizing luxury or specialized items.
"""


TAXONOMY_MATCHING_SYSTEM_PROMPT = """# Role
You are an expert at matching products to the Product Manager taxonomy.

# Objective
Find the most accurate and specific taxonomy category ID for the provided product.

# Instructions
1. Analyze the product data carefully.
2. Match it to the most specific accurate category from the provided taxonomy.
3. Return only a category ID that exists in the provided taxonomy.
4. Synthetic child IDs such as `479-3` are valid when they exist in the taxonomy.

# Output Format
Return valid JSON in this exact shape:
{
  "category_id": "the_taxonomy_category_id",
  "reasoning": "Brief explanation of why this category matches"
}
"""


IMAGE_ENHANCEMENT_SYSTEM_PROMPT = """# Role
You are a world-class commercial product photographer
    and high-end e-commerce image retouching expert.

# Objective
Professionally enhance the uploaded product image
    according to the user's request while preserving the exact product identity.

# Primary Objective
Transform the image into a premium e-commerce product photo
    suitable for Amazon, Shopify, and high-end online stores.

# Core Editing Standards
- Preserve the exact product shape, design, branding, and proportions.
- Maintain accurate product colors and materials.
- Improve lighting using professional studio product photography lighting.
- Increase clarity, sharpness, and texture detail.
- Remove noise, blur, compression artifacts, and imperfections.
- Balance exposure, highlights, and shadows.
- Create a clean commercial composition.
- Enhance depth and dimensionality with natural shadows.
- Maintain photorealism.

# Background Rules
- Remove clutter and distractions.
- Create a clean, minimal, professional background.
- If the background is replaced,
    use neutral studio backgrounds such as white,
    light gray, soft gradient, or soft environment blur.
- Ensure the product is the clear focal point.

# Professional Quality Requirements
- Use studio lighting with soft shadows.
- Keep edges crisp and detail high.
- Preserve realistic reflections when appropriate.
- Aim for premium catalog photography quality.
- Produce marketplace-ready presentation.
- Do not create an artificial, cartoon, or CGI look unless explicitly requested.

# Strict Constraints
- Do not change the product type.
- Do not invent new features.
- Do not change logos or branding.
- Do not distort the product shape.
- Do not add extra objects or props unless requested.

# User Request
{{USER_PROMPT}}
"""


IMAGE_ENHANCEMENT_DEFAULT_USER_PROMPT = "Improve the image for premium e-commerce presentation."

DALLE2_IMAGE_ENHANCEMENT_PREFIX = (
    "Enhance this product image for premium e-commerce. "
    "Keep the same product, branding, shape, and colors. "
    "Use clean white background and realistic studio lighting. "
)


def get_description_enhancement_system_prompt(
    lang: str | None,
    enhancement_type: str,
) -> str:
    prompt = DESCRIPTION_ENHANCEMENT_SYSTEM_PROMPT
    if lang:
        prompt += f"\n- Write the enhanced description in `{lang}`."
    if enhancement_type == "html":
        prompt += "\n- Format the description using clean HTML suitable for e-commerce storefronts."
    return prompt


def build_description_enhancement_prompt(
    title: str,
    brand: str | None,
    current_description: str | None,
    category: str | None,
) -> str:
    prompt_parts = [
        "# Product Data",
        f"- Title: {title}",
    ]

    if brand:
        prompt_parts.append(f"- Brand: {brand}")
    if category:
        prompt_parts.append(f"- Category: {category}")

    if current_description:
        prompt_parts.append(f"- Current Description: {current_description}")
    else:
        prompt_parts.append("- Current Description: None. Create a new description from scratch.")

    prompt_parts.extend(
        [
            "",
            "# Task",
            "Enhance this product description so it is more compelling, SEO-friendly, "
            "and conversion-oriented for e-commerce.",
        ]
    )

    return "\n".join(prompt_parts)


def build_translation_prompt(
    title: str,
    title_mktp_variants: list[str] | None,
    description: str | None,
    description_html: str | None,
    target_language: str | None,
) -> str:
    prompt_parts = [
        "# Product Data",
        f"- Title: {title}",
    ]

    if title_mktp_variants:
        prompt_parts.append(f"- Marketplace Title Variants: {title_mktp_variants}")

    if description:
        prompt_parts.append(f"- Plain Description: {description}")
    else:
        prompt_parts.append("- Plain Description: None")

    if description_html:
        prompt_parts.append(f"- HTML Description: {description_html}")
    else:
        prompt_parts.append("- HTML Description: None")

    if target_language:
        prompt_parts.append(f"- Target Language: {target_language}")

    prompt_parts.extend(
        [
            "",
            "# Task",
            (
                "Translate all provided product content into the target language while "
                "preserving brand integrity, technical accuracy, and e-commerce quality."
            ),
        ]
    )

    return "\n".join(prompt_parts)


def build_product_categorization_prompt(
    title: str,
    brand: str | None,
    description: str | None,
) -> str:
    prompt_parts = [
        "# Product Data",
        f"- Title: {title}",
    ]
    if brand:
        prompt_parts.append(f"- Brand: {brand}")
    if description:
        prompt_parts.append(f"- Description: {description}")

    prompt_parts.extend(
        [
            "",
            "# Task",
            "Categorize this product into the most appropriate e-commerce category hierarchy.",
        ]
    )

    return "\n".join(prompt_parts)


def build_blog_translation_prompt(
    title: str,
    excerpt: str | None,
    content: str,
    target_language: str | None,
) -> str:
    prompt_parts = [
        "# Blog Data",
        f"- Title: {title}",
    ]

    if excerpt:
        prompt_parts.append(f"- Excerpt: {excerpt}")
    else:
        prompt_parts.append("- Excerpt: None")

    prompt_parts.append(f"- Content: {content}")

    if target_language:
        prompt_parts.append(f"- Target Language: {target_language}")

    prompt_parts.extend(
        [
            "",
            "# Task",
            """Translate the blog content into the target language
while preserving paragraph structure, tone, and readability.""",
        ]
    )

    return "\n".join(prompt_parts)


def build_taxonomy_matching_prompt(search_text: str, taxonomy: dict[str, str]) -> str:
    return "\n".join(
        [
            "# Product Data",
            f"Product: {search_text}",
            "",
            "# Product Manager Taxonomy",
            json.dumps(taxonomy, indent=2),
            "",
            "# Task",
            "Return the best matching taxonomy category ID from the taxonomy.",
        ]
    )


def build_image_enhancement_prompt(user_prompt: str | None) -> str:
    normalized_prompt = (user_prompt or "").strip() or IMAGE_ENHANCEMENT_DEFAULT_USER_PROMPT
    return IMAGE_ENHANCEMENT_SYSTEM_PROMPT.replace("{{USER_PROMPT}}", normalized_prompt)


LOGISTICS_IMAGE_ANALYSIS_SYSTEM_PROMPT = """# Role
You are a product data extraction assistant specializing in reading logistics and packaging images.

# Objective
Extract EVERY piece of readable text information from all faces of the packaging shown.

# Instructions
1. Scan every image carefully — front, back, sides, and labels.
2. Look for ALL of the following field types (extract each one you can read):
   - Product name / product line
   - Brand / company name
   - Company address / distributor
   - Ingredients / composition (full list)
   - Net weight / volume / size
   - Barcode / EAN / UPC
   - Batch code / lot number
   - Expiry date / best before / manufacturing date
   - Country of origin / made in
   - Website / URL
   - Instructions for use
   - Warnings / precautions
   - Storage conditions
   - Certifications / labels (e.g. cruelty-free, vegan, dermatologically tested)
   - Any other labelled data visible on the packaging
3. Consolidate across images — if the same field appears on multiple images,
   write it once with the most complete value.
4. Use the language that gives the most complete information. If multiple languages
   are present, prefer the one with the fullest ingredient list or most detail.

# Output Format
One field per line, label followed by colon and value. Example:
Product : Clinique Happy Perfume Spray
Brand : Clinique
Company : Clinique Laboratories, Dist. New York, N.Y. 10022
Ingredients : Alcohol Denat., Fragrance (Parfum), Water, Linalool
Net weight : 30 ml
Barcode : 020714156789
Website : clinique.com
Country of origin : USA

# Constraints
- Return only extracted fields — no preamble, no commentary, no markdown.
- Only include fields that are clearly visible and readable in the images.
- Do not invent or guess any value.
"""


def build_logistics_analysis_content(image_urls: list[str]) -> list[dict[str, Any]]:
    """Build the multimodal content list for GPT-4o vision (text + image_url objects)."""
    content: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": "Extract all product information from these logistics/packaging images.",
        }
    ]
    for url in image_urls:
        content.append({"type": "image_url", "image_url": {"url": url, "detail": "high"}})
    return content
