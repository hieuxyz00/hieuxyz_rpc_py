import datetime
import sys


class Logger:
    @staticmethod
    def _get_timestamp() -> str:
        return datetime.datetime.now(datetime.UTC).isoformat().replace("+00:00", "Z")

    @staticmethod
    def info(message: str) -> None:
        print(f"[INFO] {Logger._get_timestamp()} - {message}", flush=True)

    @staticmethod
    def warn(message: str) -> None:
        print(f"[WARN] {Logger._get_timestamp()} - {message}", flush=True)

    @staticmethod
    def error(message: str) -> None:
        print(f"[ERROR] {Logger._get_timestamp()} - {message}", file=sys.stderr, flush=True)


logger = Logger
