import os
import time
from datetime import datetime

from settings import load_local_env


load_local_env()


class SchedulerService:
    def __init__(self, agent) -> None:
        self.agent = agent
        self.interval_minutes = int(os.getenv("SCHEDULE_INTERVAL_MINUTES", "60"))
        self.daily_hour = int(os.getenv("SCHEDULE_DAILY_HOUR", "8"))
        self.mode = os.getenv("SCHEDULE_MODE", "interval").strip().lower()
        self._last_run_marker = None

    def should_run_now(self) -> bool:
        now = datetime.now()
        if self.mode == "daily":
            marker = now.strftime("%Y-%m-%d")
            return now.hour >= self.daily_hour and marker != self._last_run_marker
        return True

    def mark_run(self) -> None:
        self._last_run_marker = datetime.now().strftime("%Y-%m-%d")

    def run_forever(self) -> None:
        print(f"Scheduler started in {self.mode} mode.")
        while True:
            try:
                if self.should_run_now():
                    self.agent.run()
                    self.mark_run()
            except Exception as exc:
                print(f"Scheduler run failed: {exc}")
            time.sleep(max(self.interval_minutes, 1) * 60)
