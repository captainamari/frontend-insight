from __future__ import annotations

from dataclasses import dataclass


@dataclass
class BatchQueueStatus:
    """Tracks in-process ingestion batch queue backpressure for /health/ready.

    In P0 no ingestion pipeline is active yet (depth=0); P1 binds the real
    EventBatchWriter asyncio.Queue to this status tracker.
    """

    capacity: int = 20000
    depth: int = 0
    high_watermark_ratio: float = 0.9

    @property
    def accepting_writes(self) -> bool:
        if self.capacity <= 0:
            return False
        return self.depth < int(self.capacity * self.high_watermark_ratio)

    @property
    def utilization(self) -> float:
        if self.capacity <= 0:
            return 1.0
        return round(self.depth / self.capacity, 4)
