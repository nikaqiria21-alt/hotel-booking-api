import logging
import os
from typing import Optional

from deep_translator import LibreTranslator, MyMemoryTranslator
from django.core.cache import cache

logger = logging.getLogger(__name__)


class HotelTranslator:
    """
    სასტუმროს აღწერების მთარგმნელი (GoogleTranslator-ის გარეშე).
    - ჯერ ამოწმებს Django cache-ს (24 საათი).
    - თუ დაყენებულია LIBRETRANSLATE_URL, იყენებს LibreTranslator-ს.
    - სხვა შემთხვევაში იყენებს MyMemoryTranslator-ს.
    - შეცდომისას ლოგავს მიზეზს და უსაფრთხოდ აბრუნებს ორიგინალ ტექსტს.
    """

    def __init__(self, target_lang: str = "ka", cache_timeout: int = 60 * 60 * 24) -> None:
        self.default_target = (target_lang or "ka").strip().lower()
        self.cache_timeout = cache_timeout
        self.libre_url = (os.getenv("LIBRETRANSLATE_URL") or "").strip()
        self.libre_api_key = (os.getenv("LIBRETRANSLATE_API_KEY") or "").strip() or None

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

        if source != "auto" and source == target:
            return clean_text

        cache_key = f"hotel_tr_alt:{self.libre_url}:{source}:{target}:{hash(clean_text)}"
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

        translated_text: Optional[str] = None

        # 1. თუ მითითებულია LibreTranslate URL (მაგ. საკუთარი სერვერი ან თავსებადი endpoint)
        if self.libre_url:
            try:
                libre_source = "auto" if source == "auto" else source
                res = LibreTranslator(
                    source=libre_source,
                    target=target,
                    base_url=self.libre_url,
                    api_key=self.libre_api_key,
                ).translate(clean_text)
                if res and res.strip():
                    translated_text = res.strip()
            except Exception as exc:
                logger.warning("LibreTranslator failed (target=%s): %r", target, exc)

        # 2. უფასო სარეზერვო/ძირითადი სერვისი API გასაღების გარეშე: MyMemoryTranslator
        if not translated_text:
            try:
                # MyMemory-ს 'auto'-ს ნაცვლად კონკრეტული source ენა სჭირდება
                mm_source = "en" if source == "auto" else source
                res = MyMemoryTranslator(source=mm_source, target=target).translate(clean_text)
                if res and res.strip():
                    translated_text = res.strip()
            except Exception as exc:
                logger.warning("MyMemoryTranslator failed (target=%s): %r", target, exc)

        if translated_text:
            cache.set(cache_key, translated_text, timeout=self.cache_timeout)
            return translated_text

        return clean_text