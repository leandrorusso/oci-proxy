from oci_proxy.core.cache import Cache


def test_least_recently_used_goes_first():
    cache = Cache(2)
    cache.put("a", 1)
    cache.put("b", 2)
    cache.get("a")
    cache.put("c", 3)
    assert (cache.get("a"), cache.get("b"), cache.get("c")) == (1, None, 3)


def test_expired_and_forgotten_entries():
    cache = Cache(10)
    cache.put("expired", 1, lifetime=-1)
    cache.put("valid", 2, lifetime=60)
    assert cache.get("expired") is None and cache.get("valid") == 2
    cache.forget("valid")
    cache.forget("missing")
    assert cache.get("valid") is None
