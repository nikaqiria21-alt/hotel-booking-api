from decimal import Decimal, InvalidOperation  # ფასების ზუსტი ათობითი დამუშავებისთვის
from urllib.parse import urljoin  # შედარებითი ბმულების სრულ URL-ად გადაქცევისთვის

from bs4 import BeautifulSoup  # HTML დოკუმენტის პარსინგისთვის
import requests  # HTTP მოთხოვნების გასაგზავნად

from .models import Hotel, Room  # bookings აპლიკაციის მოდელები


class HotelScraperError(Exception):
    """სკრაბინგის პროცესში წარმოქმნილი შეცდომების კლასი."""


class HotelScraper:
    """
    უნივერსალური HTML სკრაბერი სასტუმროებისა და ნომრების ბაზაში ჩასატვირთად.
    CSS სელექტორები (hotel_selector, name_selector, price_selector და ა.შ.)
    შეგიძლია მოარგო კონკრეტული საიტის HTML სტრუქტურას.
    """

    DEFAULT_HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9,ka;q=0.8",
    }

    def __init__(self, timeout: int = 15, headers: dict[str, str] | None = None):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(self.DEFAULT_HEADERS)
        if headers:
            self.session.headers.update(headers)

    def fetch_html(self, url: str) -> str:
        """ტვირთავს გვერდის HTML კოდს URL-იდან."""
        try:
            response = self.session.get(url, timeout=self.timeout)
            response.raise_for_status()
            response.encoding = response.apparent_encoding or "utf-8"
            return response.text
        except requests.RequestException as exc:
            raise HotelScraperError(f"Failed to fetch URL '{url}': {exc}") from exc

    @staticmethod
    def _parse_price(raw_text: str | None) -> Decimal:
        """ამოიღებს რიცხვით ფასს ტექსტიდან (მაგალითად, '$120.50 / night' -> Decimal('120.50'))."""
        if not raw_text:
            return Decimal("50.00")
        cleaned = "".join(ch for ch in raw_text if ch.isdigit() or ch in {".", ","}).replace(",", "")
        if not cleaned:
            return Decimal("50.00")
        try:
            value = Decimal(cleaned)
            return value if value > 0 else Decimal("50.00")
        except InvalidOperation:
            return Decimal("50.00")

    def parse_hotels_from_html(
        self,
        html: str,
        base_url: str = "",
        default_city: str = "Tbilisi",
        hotel_selector: str = ".hotel-card",
        name_selector: str = ".hotel-name",
        city_selector: str = ".hotel-city",
        address_selector: str = ".hotel-address",
        description_selector: str = ".hotel-description",
        price_selector: str = ".room-price",
        room_number_prefix: str = "SCR",
    ) -> list[dict]:
        """
        აპარსავს HTML-ს და აბრუნებს სასტუმროებისა და საბაზისო ნომრის მონაცემების სიას.
        """
        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select(hotel_selector)
        results: list[dict] = []

        for index, card in enumerate(cards, start=1):
            name_el = card.select_one(name_selector)
            name = name_el.get_text(" ", strip=True) if name_el else ""
            if not name:
                continue

            city_el = card.select_one(city_selector)
            city = city_el.get_text(" ", strip=True) if city_el else default_city

            address_el = card.select_one(address_selector)
            address = address_el.get_text(" ", strip=True) if address_el else ""

            desc_el = card.select_one(description_selector)
            description = desc_el.get_text(" ", strip=True) if desc_el else ""

            price_el = card.select_one(price_selector)
            price_per_night = self._parse_price(price_el.get_text(" ", strip=True) if price_el else None)

            link_el = card.select_one("a[href]")
            source_url = urljoin(base_url, link_el["href"]) if (link_el and base_url) else None

            results.append(
                {
                    "name": name[:120],
                    "city": (city or default_city)[:100],
                    "address": address[:255],
                    "description": description,
                    "source_url": source_url,
                    "room": {
                        "number": f"{room_number_prefix}-{index}"[:20],
                        "room_type": Room.RoomType.DOUBLE,
                        "price_per_night": price_per_night,
                        "capacity": 2,
                        "description": f"Scraped room for {name[:120]}",
                        "is_active": True,
                    },
                }
            )

        return results

    def save_to_db(self, items: list[dict], create_default_room: bool = True) -> dict[str, int]:
        
        #ინახავს გაპარსულ სასტუმროებს (და სურვილისამებრ ნომრებს) PostgreSQL/SQLite ბაზაში.
        
        hotels_created = 0
        hotels_updated = 0
        rooms_created = 0

        for item in items:
            hotel, created = Hotel.objects.get_or_create(
                name=item["name"],
                city=item["city"],
                defaults={
                    "address": item.get("address", ""),
                    "description": item.get("description", ""),
                },
            )

            if created:
                hotels_created += 1
            else:
                updated = False
                if item.get("address") and not hotel.address:
                    hotel.address = item["address"]
                    updated = True
                if item.get("description") and not hotel.description:
                    hotel.description = item["description"]
                    updated = True
                if updated:
                    hotel.save()
                    hotels_updated += 1

            room_data = item.get("room")
            if create_default_room and room_data:
                _, room_created = Room.objects.get_or_create(
                    hotel=hotel,
                    number=room_data["number"],
                    defaults={
                        "room_type": room_data.get("room_type", Room.RoomType.DOUBLE),
                        "price_per_night": room_data.get("price_per_night", Decimal("50.00")),
                        "capacity": room_data.get("capacity", 2),
                        "description": room_data.get("description", ""),
                        "is_active": room_data.get("is_active", True),
                    },
                )
                if room_created:
                    rooms_created += 1

        return {
            "hotels_created": hotels_created,
            "hotels_updated": hotels_updated,
            "rooms_created": rooms_created,
        }

    def scrape_url(
        self,
        url: str,
        default_city: str = "Tbilisi",
        hotel_selector: str = ".hotel-card",
        name_selector: str = ".hotel-name",
        city_selector: str = ".hotel-city",
        address_selector: str = ".hotel-address",
        description_selector: str = ".hotel-description",
        price_selector: str = ".room-price",
        create_default_room: bool = True,
    ) -> dict[str, int]:
        """სრული ციკლი: HTML-ის წამოღება -> პარსინგი -> ბაზაში შენახვა."""
        html = self.fetch_html(url)
        items = self.parse_hotels_from_html(
            html=html,
            base_url=url,
            default_city=default_city,
            hotel_selector=hotel_selector,
            name_selector=name_selector,
            city_selector=city_selector,
            address_selector=address_selector,
            description_selector=description_selector,
            price_selector=price_selector,
        )
        return self.save_to_db(items=items, create_default_room=create_default_room)