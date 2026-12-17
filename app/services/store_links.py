from urllib.parse import quote_plus


def build_store_links(search_query: str) -> list[dict[str, str]]:
    """Builds reliable deep-search links for major Thai home/storage retailers.

    Uses Google site-search for HomePro so links never break when HomePro changes /search routes.
    """
    q = (search_query or "").strip()
    if not q:
        return []
    encoded = quote_plus(q)
    return [
        {"store": "IKEA", "url": f"https://www.ikea.com/th/th/search/?q={encoded}"},
        {"store": "HomePro", "url": f"https://www.google.com/search?q=site%3Ahomepro.co.th+{encoded}"},
        {"store": "Shopee", "url": f"https://shopee.co.th/search?keyword={encoded}"},
        {"store": "Lazada", "url": f"https://www.lazada.co.th/catalog/?q={encoded}"},
    ]
