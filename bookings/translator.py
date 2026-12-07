from typing import Optional

from deep_translator import GoogleTranslator
from django.core.cache import cache


class HotelTranslator:
    """
    ყველაზე მარტივი Google Translate wrapper (API გასაღების გარეშე).
    იყენებს GoogleTranslator-ს და ქეშავს შედეგს 24 საათით.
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
        # ცარიელ ტექსტს უცვლელად ვაბრუნებთ
        if not text or not text.strip():
            return text

        clean_text = text.strip()
        target = (target_lang or self.default_target).strip().lower()
        source = (source_lang or "auto").strip().lower()

        # ქეშში შემოწმება
        cache_key = f"gt:{source}:{target}:{hash(clean_text)}"
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

        # პირდაპირ Google Translate
        try:
            translated = GoogleTranslator(source=source, target=target).translate(clean_text)
            if translated and translated.strip():
                result = translated.strip()
                cache.set(cache_key, result, timeout=self.cache_timeout)
                return result
        except Exception:
            pass

        # თუ თარგმნა ვერ მოხერხდა, ვბრუნდებით ორიგინალ ტექსტზე
        return clean_text