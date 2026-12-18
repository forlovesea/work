import csv
import math
import os
import sqlite3
import tempfile
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook


EXCEL_MAX_DATA_ROWS = 1_048_575
PLOT_MAX_POINTS = 2_000
RAW_PLOT_LIMIT = 50_000
COMMIT_INTERVAL_SECONDS = 5
COMMIT_BATCH_SIZE = 1_000
DEFAULT_TIMEOUT_REASON = "timeout / 응답 없음"


class MeasurementStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, timeout=30)
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA synchronous=FULL")
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS measurements ("
            "id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, voltage REAL NOT NULL)"
        )
        self.connection.execute(
            "CREATE INDEX IF NOT EXISTS measurements_timestamp "
            "ON measurements(timestamp)"
        )
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS measurement_minutes ("
            "bucket TEXT PRIMARY KEY, "
            "first_id INTEGER NOT NULL, first_timestamp TEXT NOT NULL, first_voltage REAL NOT NULL, "
            "minimum_id INTEGER NOT NULL, minimum_timestamp TEXT NOT NULL, minimum_voltage REAL NOT NULL, "
            "maximum_id INTEGER NOT NULL, maximum_timestamp TEXT NOT NULL, maximum_voltage REAL NOT NULL, "
            "last_id INTEGER NOT NULL, last_timestamp TEXT NOT NULL, last_voltage REAL NOT NULL)"
        )
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS measurement_timeouts ("
            "id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, ended_at TEXT, "
            "reason TEXT NOT NULL DEFAULT 'timeout / 응답 없음')"
        )
        timeout_columns = {
            row[1]
            for row in self.connection.execute(
                "PRAGMA table_info(measurement_timeouts)"
            )
        }
        if "reason" not in timeout_columns:
            self.connection.execute(
                "ALTER TABLE measurement_timeouts ADD COLUMN reason "
                "TEXT NOT NULL DEFAULT 'timeout / 응답 없음'"
            )
        self.connection.execute(
            "CREATE INDEX IF NOT EXISTS measurement_timeouts_started_at "
            "ON measurement_timeouts(started_at)"
        )
        self.connection.commit()
        self.pending = 0
        self.last_commit = time.monotonic()

    def append(self, timestamp, voltage):
        if not math.isfinite(voltage):
            raise ValueError("Measurement voltage must be finite")
        cursor = self.connection.execute(
            "INSERT INTO measurements(timestamp, voltage) VALUES (?, ?)",
            (timestamp.isoformat(timespec="microseconds"), voltage),
        )
        sample_id = cursor.lastrowid
        timestamp_text = timestamp.isoformat(timespec="microseconds")
        bucket = timestamp.replace(second=0, microsecond=0).isoformat(
            timespec="microseconds"
        )
        self.connection.execute(
            "INSERT INTO measurement_minutes("
            "bucket, first_id, first_timestamp, first_voltage, "
            "minimum_id, minimum_timestamp, minimum_voltage, "
            "maximum_id, maximum_timestamp, maximum_voltage, "
            "last_id, last_timestamp, last_voltage) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(bucket) DO UPDATE SET "
            "first_id = CASE WHEN excluded.first_id < first_id THEN excluded.first_id ELSE first_id END, "
            "first_timestamp = CASE WHEN excluded.first_id < first_id THEN excluded.first_timestamp ELSE first_timestamp END, "
            "first_voltage = CASE WHEN excluded.first_id < first_id THEN excluded.first_voltage ELSE first_voltage END, "
            "minimum_id = CASE WHEN excluded.minimum_voltage < minimum_voltage THEN excluded.minimum_id ELSE minimum_id END, "
            "minimum_timestamp = CASE WHEN excluded.minimum_voltage < minimum_voltage THEN excluded.minimum_timestamp ELSE minimum_timestamp END, "
            "minimum_voltage = MIN(minimum_voltage, excluded.minimum_voltage), "
            "maximum_id = CASE WHEN excluded.maximum_voltage > maximum_voltage THEN excluded.maximum_id ELSE maximum_id END, "
            "maximum_timestamp = CASE WHEN excluded.maximum_voltage > maximum_voltage THEN excluded.maximum_timestamp ELSE maximum_timestamp END, "
            "maximum_voltage = MAX(maximum_voltage, excluded.maximum_voltage), "
            "last_id = CASE WHEN excluded.last_id > last_id THEN excluded.last_id ELSE last_id END, "
            "last_timestamp = CASE WHEN excluded.last_id > last_id THEN excluded.last_timestamp ELSE last_timestamp END, "
            "last_voltage = CASE WHEN excluded.last_id > last_id THEN excluded.last_voltage ELSE last_voltage END",
            (
                bucket,
                sample_id,
                timestamp_text,
                voltage,
                sample_id,
                timestamp_text,
                voltage,
                sample_id,
                timestamp_text,
                voltage,
                sample_id,
                timestamp_text,
                voltage,
            ),
        )
        self.pending += 1
        now = time.monotonic()
        if (
            self.pending >= COMMIT_BATCH_SIZE
            or now - self.last_commit >= COMMIT_INTERVAL_SECONDS
        ):
            self.flush()

    def start_timeout(self, timestamp, reason=DEFAULT_TIMEOUT_REASON):
        cursor = self.connection.execute(
            "INSERT INTO measurement_timeouts(started_at, reason) VALUES (?, ?)",
            (timestamp.isoformat(timespec="microseconds"), reason),
        )
        self.pending += 1
        now = time.monotonic()
        if (
            self.pending >= COMMIT_BATCH_SIZE
            or now - self.last_commit >= COMMIT_INTERVAL_SECONDS
        ):
            self.flush()
        return cursor.lastrowid

    def end_timeout(self, timeout_id, timestamp):
        cursor = self.connection.execute(
            "UPDATE measurement_timeouts SET ended_at = ? "
            "WHERE id = ? AND ended_at IS NULL",
            (timestamp.isoformat(timespec="microseconds"), timeout_id),
        )
        if cursor.rowcount != 1:
            raise ValueError(f"Unknown or already closed timeout interval: {timeout_id}")
        self.pending += 1
        now = time.monotonic()
        if (
            self.pending >= COMMIT_BATCH_SIZE
            or now - self.last_commit >= COMMIT_INTERVAL_SECONDS
        ):
            self.flush()

    def flush(self):
        if self.pending:
            self.connection.commit()
            self.pending = 0
            self.last_commit = time.monotonic()

    def close(self):
        if self.connection is None:
            return
        self.flush()
        self.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.connection.close()
        self.connection = None

    def count(self):
        return self.connection.execute(
            "SELECT COUNT(*) FROM measurements"
        ).fetchone()[0]

    def timeout_count(self):
        return self.connection.execute(
            "SELECT COUNT(*) FROM measurement_timeouts"
        ).fetchone()[0]

    def bounds(self):
        row = self.connection.execute(
            "SELECT (SELECT timestamp FROM measurements ORDER BY timestamp LIMIT 1), "
            "(SELECT timestamp FROM measurements ORDER BY timestamp DESC LIMIT 1)"
        ).fetchone()
        timeout_bounds = self.connection.execute(
            "SELECT MIN(started_at), MAX(COALESCE(ended_at, started_at)) "
            "FROM measurement_timeouts"
        ).fetchone()
        timestamps = [
            datetime.fromisoformat(value)
            for value in (*row, *timeout_bounds)
            if value is not None
        ]
        if not timestamps:
            return None
        latest_timeout = self.connection.execute(
            "SELECT ended_at FROM measurement_timeouts "
            "WHERE ended_at IS NULL ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if latest_timeout is not None:
            timestamps.append(datetime.now())
        return min(timestamps), max(timestamps)

    def timeout_ranges(self, start, end):
        start_text = start.isoformat(timespec="microseconds")
        end_text = end.isoformat(timespec="microseconds")
        rows = self.connection.execute(
            "SELECT started_at, ended_at, reason FROM measurement_timeouts "
            "WHERE started_at <= ? AND (ended_at IS NULL OR ended_at >= ?) "
            "ORDER BY started_at",
            (end_text, start_text),
        )
        return [
            (
                datetime.fromisoformat(started_at),
                datetime.fromisoformat(ended_at) if ended_at else datetime.now(),
                reason,
            )
            for started_at, ended_at, reason in rows
        ]

    def recent(self, limit):
        rows = self.connection.execute(
            "SELECT timestamp, voltage FROM measurements "
            "ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        rows.reverse()
        return [(datetime.fromisoformat(timestamp), voltage) for timestamp, voltage in rows]

    def plot_range(self, start, end, max_points=PLOT_MAX_POINTS):
        start_text = start.isoformat(timespec="microseconds")
        end_text = end.isoformat(timespec="microseconds")
        count = self.connection.execute(
            "SELECT COUNT(*) FROM measurements WHERE timestamp BETWEEN ? AND ?",
            (start_text, end_text),
        ).fetchone()[0]
        if count == 0:
            return []

        if count <= max_points:
            cursor = self.connection.execute(
                "SELECT id, timestamp, voltage FROM measurements "
                "WHERE timestamp BETWEEN ? AND ? ORDER BY id",
                (start_text, end_text),
            )
            return [
                (datetime.fromisoformat(timestamp), voltage)
                for _, timestamp, voltage in cursor
            ]

        if count > RAW_PLOT_LIMIT:
            start_bucket = start.replace(second=0, microsecond=0).isoformat(
                timespec="microseconds"
            )
            end_bucket = end.replace(second=0, microsecond=0).isoformat(
                timespec="microseconds"
            )
            rollups = self.connection.execute(
                "SELECT first_id, first_timestamp, first_voltage, "
                "minimum_id, minimum_timestamp, minimum_voltage, "
                "maximum_id, maximum_timestamp, maximum_voltage, "
                "last_id, last_timestamp, last_voltage "
                "FROM measurement_minutes WHERE bucket BETWEEN ? AND ? ORDER BY bucket",
                (start_bucket, end_bucket),
            )
            candidates = {}
            for row in rollups:
                for offset in range(0, len(row), 3):
                    sample_id, timestamp, voltage = row[offset : offset + 3]
                    if start_text <= timestamp <= end_text:
                        candidates[sample_id] = (sample_id, timestamp, voltage)
            rows = [candidates[key] for key in sorted(candidates)]
            return self._downsample(rows, len(rows), max_points)

        cursor = self.connection.execute(
            "SELECT id, timestamp, voltage FROM measurements "
            "WHERE timestamp BETWEEN ? AND ? ORDER BY id",
            (start_text, end_text),
        )
        return self._downsample(cursor, count, max_points)

    @staticmethod
    def _downsample(rows, count, max_points):
        if count <= max_points:
            return [
                (datetime.fromisoformat(timestamp), voltage)
                for _, timestamp, voltage in rows
            ]
        bucket_count = max(1, max_points // 4)
        bucket_size = math.ceil(count / bucket_count)
        plotted = []
        current_bucket = None
        first = last = minimum = maximum = None

        def finish_bucket():
            rows = {row[0]: row for row in (first, minimum, maximum, last)}
            plotted.extend(
                (datetime.fromisoformat(row[1]), row[2])
                for row in sorted(rows.values())
            )

        for index, row in enumerate(rows):
            bucket = index // bucket_size
            if bucket != current_bucket:
                if current_bucket is not None:
                    finish_bucket()
                current_bucket = bucket
                first = last = minimum = maximum = row
            else:
                last = row
                if row[2] < minimum[2]:
                    minimum = row
                if row[2] > maximum[2]:
                    maximum = row
        finish_bucket()
        return plotted

    @staticmethod
    def _reader(database_path):
        uri = f"{Path(database_path).resolve().as_uri()}?mode=ro"
        return sqlite3.connect(uri, uri=True, timeout=30)

    @classmethod
    def export_csv(cls, database_path, output_path, progress_callback=None):
        output_path = Path(output_path)
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                newline="",
                encoding="utf-8-sig",
                suffix=".tmp",
                prefix=f"{output_path.stem}_",
                dir=output_path.parent,
                delete=False,
            ) as file:
                temporary_path = Path(file.name)
                writer = csv.writer(file)
                writer.writerow(("시간", "전압 (V)", "상태", "종료 시간"))
                with closing(cls._reader(database_path)) as connection:
                    total = cls._export_total(connection)
                    completed = 0
                    if progress_callback:
                        progress_callback(completed, total, "writing")
                    cursor = cls._export_rows(connection)
                    while True:
                        rows = cursor.fetchmany(10_000)
                        if not rows:
                            break
                        writer.writerows(
                            cls._format_export_row(row) for row in rows
                        )
                        completed += len(rows)
                        if progress_callback:
                            progress_callback(completed, total, "writing")
            if progress_callback:
                progress_callback(completed, total, "finalizing")
            os.replace(temporary_path, output_path)
            if progress_callback:
                progress_callback(completed, total, "done")
        finally:
            if temporary_path and temporary_path.exists():
                temporary_path.unlink()

    @classmethod
    def export_excel(
        cls, database_path, output_path, max_rows_per_sheet=EXCEL_MAX_DATA_ROWS,
        progress_callback=None,
    ):
        output_path = Path(output_path)
        temporary_path = None
        workbook = Workbook(write_only=True)
        try:
            with tempfile.NamedTemporaryFile(
                suffix=".xlsx",
                prefix=f"{output_path.stem}_",
                dir=output_path.parent,
                delete=False,
            ) as file:
                temporary_path = Path(file.name)

            sheet_number = 0
            sheet = cls._new_sheet(workbook, sheet_number)
            rows_in_sheet = 0
            with closing(cls._reader(database_path)) as connection:
                total = cls._export_total(connection)
                completed = 0
                if progress_callback:
                    progress_callback(completed, total, "writing")
                cursor = cls._export_rows(connection)
                while True:
                    rows = cursor.fetchmany(10_000)
                    if not rows:
                        break
                    for timestamp, voltage, status, ended_at in rows:
                        if rows_in_sheet >= max_rows_per_sheet:
                            sheet_number += 1
                            sheet = cls._new_sheet(workbook, sheet_number)
                            rows_in_sheet = 0
                        sheet.append(
                            (
                                datetime.fromisoformat(timestamp),
                                voltage,
                                status,
                                datetime.fromisoformat(ended_at) if ended_at else None,
                            )
                        )
                        rows_in_sheet += 1
                        completed += 1
                        if progress_callback and completed % 1000 == 0:
                            progress_callback(completed, total, "writing")
            if progress_callback:
                progress_callback(completed, total, "finalizing")
            workbook.save(temporary_path)
            os.replace(temporary_path, output_path)
            if progress_callback:
                progress_callback(completed, total, "done")
        finally:
            workbook.close()
            if temporary_path and temporary_path.exists():
                temporary_path.unlink()

    @staticmethod
    def _export_total(connection):
        # Count and export the same snapshot even while measurement continues.
        connection.execute("BEGIN")
        return connection.execute(
            "SELECT (SELECT COUNT(*) FROM measurements) + "
            "(SELECT COUNT(*) FROM measurement_timeouts)"
        ).fetchone()[0]

    @staticmethod
    def _new_sheet(workbook, sheet_number):
        name = "전압 측정" if sheet_number == 0 else f"전압 측정 {sheet_number + 1}"
        sheet = workbook.create_sheet(name)
        sheet.append(("시간", "전압 (V)", "상태", "종료 시간"))
        return sheet

    @staticmethod
    def _export_rows(connection):
        return connection.execute(
            "SELECT timestamp, voltage, status, ended_at FROM ("
            "SELECT timestamp, voltage, '' AS status, NULL AS ended_at, "
            "0 AS row_type, id AS row_id FROM measurements "
            "UNION ALL "
            "SELECT started_at AS timestamp, NULL AS voltage, "
            "reason AS status, ended_at, "
            "1 AS row_type, id AS row_id FROM measurement_timeouts"
            ") ORDER BY timestamp, row_type, row_id"
        )

    @staticmethod
    def _format_export_row(row):
        timestamp, voltage, status, ended_at = row
        return (
            datetime.fromisoformat(timestamp).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
            voltage,
            status,
            datetime.fromisoformat(ended_at).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
            if ended_at
            else "",
        )
