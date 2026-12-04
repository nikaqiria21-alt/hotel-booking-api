"""
ASGI config for config project.

It exposes the ASGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/6.1/howto/deployment/asgi/
"""

import os  # გარემოს ცვლადებისთვის
from channels.auth import AuthMiddlewareStack  # WebSocket scope-ში self.scope["user"]-ის ჩასასმელად
from channels.routing import ProtocolTypeRouter, URLRouter  # HTTP და WebSocket პროტოკოლების გაყოფა
from django.core.asgi import get_asgi_application  # სტანდარტული Django ASGI აპლიკაცია

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

# აუცილებლად გამოიძახე get_asgi_application()-მდე, რომ Django apps/models სწორად ჩაიტვირთოს
django_asgi_app = get_asgi_application()

from bookings.routing import websocket_urlpatterns  # noqa: E402

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": AuthMiddlewareStack(
            URLRouter(websocket_urlpatterns)
        ),
    }
)