"""
AI Service for Product Description Enhancement using DeepSeek and OpenAI.
"""

import json
import os
from typing import Any, Literal

from openai import OpenAI

from utils.ai_prompts import (
    BLOG_TRANSLATION_SYSTEM_PROMPT,
    LOGISTICS_IMAGE_ANALYSIS_SYSTEM_PROMPT,
    PRODUCT_CATEGORIZATION_SYSTEM_PROMPT,
    TAXONOMY_MATCHING_SYSTEM_PROMPT,
    TRANSLATION_SYSTEM_PROMPT,
    build_blog_translation_prompt,
    build_description_enhancement_prompt,
    build_logistics_analysis_content,
    build_product_categorization_prompt,
    build_taxonomy_matching_prompt,
    build_translation_prompt,
    get_description_enhancement_system_prompt,
)
from utils.logging_config import get_logger

logger = get_logger(__name__)


class AIService:
    """AI service for product description enhancement."""

    def __init__(self) -> None:
        """Initialize AI service with DeepSeek API."""
        self.base_url = "https://api.deepseek.com"
        self.api_key = self._get_provider_api_key("deepseek")
        self.client = OpenAI(base_url=self.base_url, api_key=self.api_key)
        self.openai_api_key = self._get_provider_api_key("openai")
        self.openai_client = OpenAI(api_key=self.openai_api_key)

    def _validate_api_key(self, api_key: str | None, env_name: str) -> str:
        """Validate a provider API key loaded from environment."""
        if not api_key:
            raise ValueError(f"{env_name} not found in environment variables")
        if len(api_key) < 10:
            raise ValueError(f"{env_name} appears invalid - too short")
        return api_key

    def _get_provider_api_key(
        self,
        provider: Literal["deepseek", "openai"],
    ) -> str:
        """Load and validate an API key for the requested provider."""
        env_names = {
            "deepseek": "DEEPSEEK_API_KEY",
            "openai": "OPENAI_API_KEY",
        }
        env_name = env_names[provider]
        return self._validate_api_key(os.getenv(env_name), env_name)

    def _success_response(self, **payload: Any) -> dict[str, Any]:
        """Build a standardized successful AI response payload."""
        return {"success": True, **payload}

    def _error_response(self, error: str, **payload: Any) -> dict[str, Any]:
        """Build a standardized failed AI response payload."""
        return {"success": False, "error": error, **payload}

    def enhance_product_description(
        self,
        title: str,
        brand: str | None = None,
        current_description: str | None = None,
        category: str | None = None,
        lang: str | None = None,
        enhancement_type: Literal["plain_text", "html"] = "plain_text",
    ) -> dict[str, Any]:
        """Enhance product description using AI based on title, brand, and current description."""
        try:
            system_prompt = self._get_system_prompt(
                purpose="enhancement",
                enhancement_type=enhancement_type,
                lang=lang,
            )
            user_prompt = self._build_user_prompt(
                title,
                brand,
                current_description,
                category,
            )
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]

            response = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=messages,
                response_format={"type": "json_object"},
                temperature=0.7,
            )

            result = json.loads(response.choices[0].message.content)

            logger.info(f"Successfully enhanced description for product: {title}")
            return self._success_response(
                enhanced_description=result.get("enhanced_description", ""),
                key_features=result.get("key_features", []),
                marketing_highlights=result.get("marketing_highlights", []),
                original_description=current_description or "",
                improvements_made=result.get("improvements_made", []),
            )

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse AI response as JSON: {e}")
            return self._error_response(
                "Failed to parse AI response",
                enhanced_description=current_description or "",
                original_description=current_description or "",
            )
        except Exception as e:
            logger.error(f"Error enhancing product description: {e}")
            return self._error_response(
                str(e),
                enhanced_description=current_description or "",
                original_description=current_description or "",
            )

    def _get_system_prompt(
        self,
        purpose: str = "enhancement",
        enhancement_type: Literal["plain_text", "html"] = "plain_text",
        lang: str | None = None,
    ) -> str:
        """Get system prompt for AI description enhancement or translation."""
        if purpose == "enhancement":
            return get_description_enhancement_system_prompt(lang, enhancement_type)
        if purpose == "translation":
            return TRANSLATION_SYSTEM_PROMPT
        if purpose == "blog_translation":
            return BLOG_TRANSLATION_SYSTEM_PROMPT
        raise ValueError(f"Unknown purpose: {purpose}. Must be 'enhancement' or 'translation'")

    def _build_user_prompt(
        self,
        title: str,
        brand: str | None = None,
        current_description: str | None = None,
        category: str | None = None,
        purpose: str = "enhancement",
        title_MKTP_variants: list[str] | None = None,
        target_language: str | None = None,
        current_description_html: str | None = None,
    ) -> str:
        """Build user prompt with product information for enhancement or translation."""
        if purpose == "enhancement":
            return self._build_enhancement_prompt(
                title,
                brand,
                current_description,
                category,
            )
        if purpose == "translation":
            return self._build_translation_prompt(
                title,
                title_MKTP_variants,
                current_description,
                current_description_html,
                target_language,
            )
        if purpose == "blog_translation":
            return build_blog_translation_prompt(
                title=title,
                excerpt=brand,
                content=current_description or current_description_html or "",
                target_language=target_language,
            )
        raise ValueError(f"Unknown purpose: {purpose}. Must be 'enhancement' or 'translation'")

    def _build_enhancement_prompt(
        self,
        title: str,
        brand: str | None,
        current_description: str | None,
        category: str | None,
    ) -> str:
        """Build user prompt for product description enhancement."""
        return build_description_enhancement_prompt(
            title=title,
            brand=brand,
            current_description=current_description,
            category=category,
        )

    def _build_translation_prompt(
        self,
        title: str,
        title_MKTP_variants: list[str] | None,
        description: str | None,
        description_html: str | None,
        target_language: str | None,
    ) -> str:
        """Build user prompt for product translation with terminology preservation guidance."""
        return build_translation_prompt(
            title=title,
            title_mktp_variants=title_MKTP_variants,
            description=description,
            description_html=description_html,
            target_language=target_language,
        )

    def test_connection(self) -> bool:
        """Test AI service connection."""
        try:
            self.client.chat.completions.create(
                model="deepseek-chat",
                messages=[{"role": "user", "content": "Hello, this is a test."}],
                max_tokens=10,
            )
            logger.info("AI service connection test successful")
            return True
        except Exception as e:
            logger.error(f"AI service connection test failed: {e}")
            return False

    def translate_product(
        self,
        product: dict[str, Any],
        source_lang: str,
        target_lang: str,
    ) -> dict[str, Any]:
        """Translate product details from original language with improved terminology."""
        original_title = product.get("title_languages", {}).get(source_lang, "") or product.get(
            "title", ""
        )
        original_title_MKTP_variants = product.get("title_MKTP_variants_languages", {}).get(
            source_lang, []
        ) or product.get("title_MKTP_variants", [])
        original_description = product.get("desc_shopify_languages", {}).get(
            source_lang, ""
        ) or product.get("desc_shopify", "")
        original_description_html = product.get("desc_html_languages", {}).get(
            source_lang, ""
        ) or product.get("desc_html", "")

        try:
            system_prompt = self._get_system_prompt(purpose="translation")
            user_prompt = self._build_user_prompt(
                title=original_title,
                title_MKTP_variants=original_title_MKTP_variants,
                current_description=original_description,
                current_description_html=original_description_html,
                target_language=target_lang,
                purpose="translation",
            )

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]

            response = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=messages,
                response_format={"type": "json_object"},
                temperature=0.7,
                max_tokens=1000,
            )

            result = json.loads(response.choices[0].message.content)

            logger.info(f"Successfully translated product: {product.get('sku')} to {target_lang}")
            return self._success_response(
                translated_title=result.get("translated_title", original_title),
                translated_title_MKTP_variants=result.get(
                    "translated_title_MKTP_variants",
                    original_title_MKTP_variants,
                ),
                translated_shopify_description=result.get(
                    "translated_shopify_description",
                    original_description,
                ),
                translated_html_description=result.get(
                    "translated_html_description",
                    original_description_html,
                ),
                target_language=target_lang,
                original_title=original_title,
                original_title_MKTP_variants=original_title_MKTP_variants,
                original_description=original_description,
            )
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse AI response as JSON: {e}")
            return self._error_response(
                "Failed to parse AI response",
                translated_title=original_title,
                translated_title_MKTP_variants=original_title_MKTP_variants,
                translated_shopify_description=original_description,
                translated_html_description=original_description_html,
                target_language=target_lang,
                original_title=original_title,
                original_title_MKTP_variants=original_title_MKTP_variants,
                original_description=original_description,
            )
        except Exception as e:
            logger.error(f"Error translating product: {e}")
            return self._error_response(
                str(e),
                translated_title=original_title,
                translated_title_MKTP_variants=original_title_MKTP_variants,
                translated_shopify_description=original_description,
                translated_html_description=original_description_html,
                target_language=target_lang,
                original_title=original_title,
                original_title_MKTP_variants=original_title_MKTP_variants,
                original_description=original_description,
            )

    def translate_text(
        self,
        text: str,
        target_lang: str,
        source_lang: str | None = None,
    ) -> dict[str, Any]:
        """Translate a plain text string into a target language."""
        original_text = str(text or "")
        if not original_text.strip():
            return self._success_response(
                translated_text=original_text,
                target_language=target_lang,
                source_language=source_lang,
            )

        try:
            source_hint = f" from {source_lang}" if source_lang else ""
            system_prompt = (
                "You are a professional e-commerce translator. "
                "Return only valid JSON with key translated_text."
            )
            user_prompt = (
                f"Translate the following text{source_hint} to {target_lang}. "
                "Preserve product and brand semantics. Do not add extra explanations.\n\n"
                f"Text:\n{original_text}"
            )
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
            response = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=messages,
                response_format={"type": "json_object"},
                temperature=0.3,
                max_tokens=1000,
            )
            result = json.loads(response.choices[0].message.content)
            translated_text = str(result.get("translated_text", original_text))
            return self._success_response(
                translated_text=translated_text,
                target_language=target_lang,
                source_language=source_lang,
            )
        except Exception as exc:
            logger.error(
                "Error translating text to %s (source=%s): %s",
                target_lang,
                source_lang,
                exc,
            )
            return self._error_response(
                str(exc),
                translated_text=original_text,
                target_language=target_lang,
                source_language=source_lang,
            )

    def categorize_product(
        self,
        title: str,
        brand: str | None = None,
        description: str | None = None,
    ) -> str:
        """
        Categorize a product using AI based on its title, brand, and description.
        Returns a category path string.
        """
        try:
            system_prompt = PRODUCT_CATEGORIZATION_SYSTEM_PROMPT
            user_prompt = build_product_categorization_prompt(
                title=title,
                brand=brand,
                description=description,
            )

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]

            response = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=messages,
                response_format={"type": "json_object"},
                temperature=0.3,
                max_tokens=500,
            )

            result: dict[str, str] = json.loads(response.choices[0].message.content)
            category: str = result.get("category", "Uncategorized")

            logger.info(f"Successfully categorized product '{title}' as: {category}")
            return category

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse AI response as JSON: {e}")
            return "Uncategorized"
        except Exception as e:
            logger.error(f"Error categorizing product: {e}")
            return "Uncategorized"

    def translate_blog(
        self,
        blog: dict[str, Any],
        source_lang: str,
        target_lang: str,
    ) -> dict[str, Any]:
        """Translate blog content from the source language to the target language."""
        translations = blog.get("translations", {})
        source_translation = translations.get(source_lang, {})

        original_title = source_translation.get("title") or blog.get("title", "")
        original_excerpt = source_translation.get("excerpt") or blog.get("excerpt", "")
        original_content = source_translation.get("content") or blog.get("content", "")

        try:
            system_prompt = self._get_system_prompt(purpose="blog_translation")
            user_prompt = build_blog_translation_prompt(
                title=original_title,
                excerpt=original_excerpt,
                content=original_content,
                target_language=target_lang,
            )

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]

            response = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=messages,
                response_format={"type": "json_object"},
                temperature=0.5,
                max_tokens=2000,
            )

            result = json.loads(response.choices[0].message.content)

            logger.info(f"Successfully translated blog {blog.get('id')} to {target_lang}")
            return self._success_response(
                translated_title=result.get("translated_title", original_title),
                translated_excerpt=result.get("translated_excerpt", original_excerpt),
                translated_content=result.get("translated_content", original_content),
                target_language=target_lang,
            )
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse blog translation response as JSON: {e}")
            return self._error_response(
                "Failed to parse AI response",
                translated_title=original_title,
                translated_excerpt=original_excerpt,
                translated_content=original_content,
                target_language=target_lang,
            )
        except Exception as e:
            logger.error(f"Error translating blog: {e}")
            return self._error_response(
                str(e),
                translated_title=original_title,
                translated_excerpt=original_excerpt,
                translated_content=original_content,
                target_language=target_lang,
            )

    def find_taxonomy_category(
        self,
        search_text: str,
        taxonomy: dict[str, str],
    ) -> dict[str, Any]:
        """
        Find the best matching category from the Product Manager taxonomy using AI.
        """
        try:
            system_prompt = TAXONOMY_MATCHING_SYSTEM_PROMPT
            user_prompt = build_taxonomy_matching_prompt(search_text, taxonomy)

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]

            response = self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                response_format={"type": "json_object"},
                temperature=0.2,
                max_tokens=300,
            )

            result = json.loads(response.choices[0].message.content)
            category_id = result.get("category_id", "")

            if category_id and category_id in taxonomy:
                category_path = taxonomy[category_id]
                logger.info(
                    f"Found taxonomy category for '{search_text}': {category_id} - {category_path}"
                )
                return {
                    "category_id": category_id,
                    "category_path": category_path,
                    "reasoning": result.get("reasoning", ""),
                }

            logger.warning(
                f"AI returned invalid category ID: {category_id}, attempting fallback search"
            )
            return self._fallback_taxonomy_search(search_text, taxonomy)

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse AI response as JSON: {e}")
            return self._fallback_taxonomy_search(search_text, taxonomy)
        except Exception as e:
            logger.error(f"Error finding taxonomy category: {e}")
            return self._fallback_taxonomy_search(search_text, taxonomy)

    def analyze_logistics_images(self, image_urls: list[str]) -> str:
        """
        Analyze logistics/packaging images and extract structured product data.

        Args:
            image_urls: List of logistics image URLs (all images of the same product)

        Returns:
            Formatted text with extracted fields (ingredients, expiry date, company, etc.)
        """
        content = build_logistics_analysis_content(image_urls)
        response = self.openai_client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": LOGISTICS_IMAGE_ANALYSIS_SYSTEM_PROMPT},
                {"role": "user", "content": content},
            ],
            max_tokens=1000,
            temperature=0,
        )
        return (response.choices[0].message.content or "").strip()

    def _fallback_taxonomy_search(
        self,
        search_text: str,
        taxonomy: dict[str, str],
    ) -> dict[str, Any]:
        """
        Fallback method to search taxonomy when AI fails.
        Uses simple keyword matching.
        """
        search_lower = search_text.lower()
        search_words = set(search_lower.split())

        best_match = None
        best_score = 0

        for cat_id, cat_path in taxonomy.items():
            cat_lower = cat_path.lower()
            cat_words = set(cat_lower.split())

            common_words = search_words.intersection(cat_words)
            score = len(common_words)

            if score > best_score:
                best_score = score
                best_match = (cat_id, cat_path)

        if best_match and best_score > 0:
            logger.info(f"Fallback search found category: {best_match[0]} - {best_match[1]}")
            return {
                "category_id": best_match[0],
                "category_path": best_match[1],
                "reasoning": f"Keyword match (score: {best_score})",
            }

        logger.warning(f"No category match found for '{search_text}'")
        return {}


ai_service = AIService()
