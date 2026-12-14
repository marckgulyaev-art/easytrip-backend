from urllib.parse import urlsplit, parse_qs
import re

def rewrite_passengers(url, adults):
    parts = urlsplit(url)
    match = re.search(r"(/search/)([A-Z0-9]+)$", parts.path)
    if match and match.group(2)[-1].isdigit():
        code = match.group(2)[:-1] + str(adults)
        return parts._replace(path=match.group(1) + code).geturl()
    return url

def test_preserves_exact_offer_and_sets_three_adults():
    original = "https://www.aviasales.ru/search/MOW2112BAK28121?t=U61234567890_signature&search_date=13122026&expected_price_currency=rub"
    result = rewrite_passengers(original, 3)
    parts = urlsplit(result)
    assert parts.path == "/search/MOW2112BAK28123"
    assert parse_qs(parts.query) == parse_qs(urlsplit(original).query)
