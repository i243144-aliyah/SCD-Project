"""Export persisted errors from both scheduled and on-demand Scout runs."""

from collections.abc import Iterator

from prometheus_client import CollectorRegistry, generate_latest
from prometheus_client.core import CounterMetricFamily

from ..repositories.raw import RawStore
from .scout import PLUGINS


class ManifestCollector:
    def __init__(self, store: RawStore) -> None:
        self.store = store

    def collect(self) -> Iterator[CounterMetricFamily]:
        errors = self.store.manifest_errors()
        counter = CounterMetricFamily("scout_errors", "Recorded source run errors", labels=["source"])
        for source in PLUGINS:
            counter.add_metric([source], errors[source])
        yield counter


def manifest_metrics(store: RawStore) -> bytes:
    registry = CollectorRegistry()
    registry.register(ManifestCollector(store))
    return generate_latest(registry)
