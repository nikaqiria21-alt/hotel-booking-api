import logging
from typing import Optional

from deep_translator import GoogleTranslator
from django.core.cache import cache

logger = logging.getLogger(__name__)


class HotelTranslator:
    """
    Google Translate wrapper (deep-translator) დიაგნოსტიკური ლოგირებით.
    """

    def __init__(self, target_lang: str = "ka", cache_timeout: int = 60 * 60 * 24) -> None:
        self.default_target = (target_lang or "ka").strip().lower()
        self.cache_timeout = cache_timeout

    def translate(
        self,
        text: str,
        target_lang: Optional[str] = None,
        source_lang: str = "auto",
    ) -> str:
        if not text or not text.strip():
            return text

        clean_text = text.strip()
        target = (target_lang or self.default_target).strip().lower()
        source = (source_lang or "auto").strip().lower()

        cache_key = f"gt_v2:{source}:{target}:{hash(clean_text)}"
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

        try:
            translated = GoogleTranslator(source=source, target=target).translate(clean_text)
            if translated and translated.strip():
                result = translated.strip()
                cache.set(cache_key, result, timeout=self.cache_timeout)
                return result
        except Exception as exc:
            logger.error("GoogleTranslator error -> target=%s, exc=%r", target, exc)
            # დროებით ვაბრუნებთ მიზეზს, რომ Swagger/API პასუხშიც გამოჩნდეს რა ბლოკავს
            return f"{clean_text} [TRANSLATE_ERR: {type(exc).__name__}: {exc}]"

        return clean_text