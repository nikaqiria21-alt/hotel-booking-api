from typing import Optional
from deep_translator import GoogleTranslator, MyMemoryTranslator


class HotelTranslator:
    def __init__(self, target_lang: str = "ka") -> None:
        self.default_target = target_lang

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
        source = source_lang.strip().lower()

        # 1. უფასო GoogleTranslator (API გასაღების გარეშე)
        try:
            translated = GoogleTranslator(source=source, target=target).translate(clean_text)
            if translated and translated.strip():
                return translated.strip()
        except Exception:
            pass

        # 2. სარეზერვო უფასო MyMemoryTranslator (თუ პირველი დროებით დაიბლოკა)
        try:
            mm_source = "en" if source == "auto" else source
            translated = MyMemoryTranslator(source=mm_source, target=target).translate(clean_text)
            if translated and translated.strip():
                return translated.strip()
        except Exception:
            pass

        # 3. თუ ინტერნეტი გათიშულია, აბრუნებს ორიგინალ ტექსტს
        return clean_text