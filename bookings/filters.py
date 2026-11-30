import django_filters
from .models import Room


class RoomFilter(django_filters.FilterSet):
    city = django_filters.CharFilter(field_name="hotel__city", lookup_expr="iexact")
    hotel = django_filters.NumberFilter(field_name="hotel__id")
    min_price = django_filters.NumberFilter(field_name="price_per_night", lookup_expr="gte")
    max_price = django_filters.NumberFilter(field_name="price_per_night", lookup_expr="lte")
    guests = django_filters.NumberFilter(field_name="capacity", lookup_expr="gte")

    has_breakfast = django_filters.BooleanFilter(method="filter_breakfast")
    has_pool = django_filters.BooleanFilter(method="filter_pool")
    has_parking = django_filters.BooleanFilter(method="filter_parking")
    has_wifi = django_filters.BooleanFilter(method="filter_wifi")

    class Meta:
        model = Room
        fields = [
            "city",
            "hotel",
            "room_type",
            "min_price",
            "max_price",
            "guests",
            "has_breakfast",
            "has_pool",
            "has_parking",
            "has_wifi",
        ]

    def _filter_service(self, queryset, value: bool, room_field: str, hotel_field: str):
        if value is None:
            return queryset
        # თუ ნომერზე მკაფიოდ არის მითითებული, იღებს room_field-ს, სხვა შემთხვევაში hotel_field-ს
        from django.db.models import Q

        if value:
            cond = Q(**{room_field: True}) | (Q(**{f"{room_field}__isnull": True}) & Q(**{hotel_field: True}))
        else:
            cond = Q(**{room_field: False}) | (Q(**{f"{room_field}__isnull": True}) & Q(**{hotel_field: False}))
        return queryset.filter(cond)

    def filter_breakfast(self, queryset, name, value):
        return self._filter_service(queryset, value, "breakfast_included", "hotel__has_breakfast")

    def filter_pool(self, queryset, name, value):
        return self._filter_service(queryset, value, "pool_access", "hotel__has_pool")

    def filter_parking(self, queryset, name, value):
        return self._filter_service(queryset, value, "parking_available", "hotel__has_parking")

    def filter_wifi(self, queryset, name, value):
        return self._filter_service(queryset, value, "wifi_available", "hotel__has_wifi")