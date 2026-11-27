import hmac

from django.conf import settings
from ninja.security import HttpBearer


class ExchangeToken(HttpBearer):
    def authenticate(self, request, token):
        expected = settings.EXCHANGE_TOKEN
        if expected and token and hmac.compare_digest(token.encode(), expected.encode()):
            return "1c"
        return None
