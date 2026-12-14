import os
import sys
import threading
import psutil


class MemoryMonitor:
    """Process RSS sampled every 50 ms; OS high-water mark where available."""
    def __enter__(self):
        self.process = psutil.Process(os.getpid())
        self.start_rss = self.peak = self.process.memory_info().rss
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._sample, daemon=True)
        self.thread.start()
        return self

    def _sample(self):
        while not self.stop.wait(.05):
            self.peak = max(self.peak, self.process.memory_info().rss)

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join()
        self.peak = max(self.peak, self.process.memory_info().rss)

    def report(self):
        out = {"rss_start_bytes": self.start_rss, "rss_sampled_peak_bytes": self.peak, "rss_sample_interval_ms": 50}
        try:
            import resource
            raw = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            out["process_lifetime_peak_rss_bytes"] = raw if sys.platform == "darwin" else raw * 1024
        except ImportError:
            pass
        return out
