from django.core.management.base import BaseCommand, CommandError

from bookings.scraper import HotelScraper, HotelScraperError


class Command(BaseCommand):
    help = "Scrape hotels and rooms from a target URL and save them to the database."

    def add_arguments(self, parser):
        parser.add_argument("url", type=str, help="Target page URL to scrape")
        parser.add_argument("--city", type=str, default="Tbilisi", help="Fallback city name")
        parser.add_argument("--hotel-selector", type=str, default=".hotel-card")
        parser.add_argument("--name-selector", type=str, default=".hotel-name")
        parser.add_argument("--city-selector", type=str, default=".hotel-city")
        parser.add_argument("--address-selector", type=str, default=".hotel-address")
        parser.add_argument("--description-selector", type=str, default=".hotel-description")
        parser.add_argument("--price-selector", type=str, default=".room-price")
        parser.add_argument(
            "--no-rooms",
            action="store_true",
            help="Create only Hotel records without default Room records",
        )

    def handle(self, *args, **options):
        scraper = HotelScraper()
        try:
            stats = scraper.scrape_url(
                url=options["url"],
                default_city=options["city"],
                hotel_selector=options["hotel_selector"],
                name_selector=options["name_selector"],
                city_selector=options["city_selector"],
                address_selector=options["address_selector"],
                description_selector=options["description_selector"],
                price_selector=options["price_selector"],
                create_default_room=not options["no_rooms"],
            )
        except HotelScraperError as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"Scraping finished: "
                f"hotels_created={stats['hotels_created']}, "
                f"hotels_updated={stats['hotels_updated']}, "
                f"rooms_created={stats['rooms_created']}"
            )
        )