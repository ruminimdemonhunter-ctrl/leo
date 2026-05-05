from core.container import ServiceContainer


def test_service_container_singleton_lookup() -> None:
    container = ServiceContainer()
    service = {"name": "logger"}

    container.register_singleton("logger", service)

    assert container.has("logger")
    assert container.get("logger") is service


def test_service_container_lazy_singleton() -> None:
    container = ServiceContainer()
    calls = {"count": 0}

    def build_service() -> dict[str, int]:
        calls["count"] += 1
        return {"value": 1}

    container.register_lazy_singleton("cache", build_service)

    first = container.get("cache")
    second = container.get("cache")

    assert first is second
    assert calls["count"] == 1
