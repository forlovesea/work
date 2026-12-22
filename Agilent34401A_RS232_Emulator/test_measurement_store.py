import csv
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

from measurement_store import MeasurementStore


class MeasurementStoreTests(unittest.TestCase):
    def test_fifteen_hour_dataset_has_bounded_plot_and_indexed_bounds(self):
        # 500 ms x 108,000 samples = 15 hours; accelerated, not a hardware soak.
        for index in range(108_000):
            self.store.append(self.first_time + timedelta(milliseconds=500 * index),
                              float(index % 11))
        self.assertEqual(self.store.count(), 108_000)
        steps = []
        self.store.connection.set_progress_handler(lambda: steps.append(1) or 0, 100)
        bounds = self.store.bounds()
        self.store.connection.set_progress_handler(None, 0)
        self.assertEqual(bounds, (self.first_time,
                                 self.first_time + timedelta(milliseconds=500 * 107_999)))
        self.assertLess(len(steps), 10, "bounds must not scan the accumulated records")
        plotted = self.store.plot_range(*bounds)
        self.assertLessEqual(len(plotted), 2000)
        self.assertEqual(min(value for _, value in plotted), 0)
        self.assertEqual(max(value for _, value in plotted), 10)

    def test_nonfinite_values_do_not_change_database(self):
        for voltage in (float("nan"), float("inf"), -float("inf")):
            with self.assertRaises(ValueError):
                self.store.append(self.first_time, voltage)
        self.assertEqual(self.store.count(), 0)

    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.database_path = Path(self.temporary_directory.name) / "measurements.sqlite3"
        self.store = MeasurementStore(self.database_path)
        self.addCleanup(self.store.close)
        self.first_time = datetime(2026, 11, 24, 13, 30, 0)

    def add_samples(self, voltages):
        for index, voltage in enumerate(voltages):
            self.store.append(self.first_time + timedelta(seconds=index), voltage)

    def test_records_are_persistent_and_plot_queries_preserve_extrema(self):
        voltages = [float(index % 5) for index in range(100)]
        voltages[23] = -20.0
        voltages[87] = 50.0
        self.add_samples(voltages)

        plot_data = self.store.plot_range(
            self.first_time,
            self.first_time + timedelta(seconds=99),
            max_points=16,
        )
        self.assertLessEqual(len(plot_data), 16)
        self.assertIn((self.first_time + timedelta(seconds=23), -20.0), plot_data)
        self.assertIn((self.first_time + timedelta(seconds=87), 50.0), plot_data)
        self.assertEqual(self.store.count(), 100)

        self.store.close()
        reopened = MeasurementStore(self.database_path)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.count(), 100)
        self.assertEqual(reopened.bounds(), (self.first_time, self.first_time + timedelta(seconds=99)))

    def test_timeout_intervals_are_persistent_and_extend_recording_bounds(self):
        started_at = self.first_time + timedelta(seconds=2)
        ended_at = self.first_time + timedelta(seconds=8)
        timeout_id = self.store.start_timeout(started_at)
        self.store.end_timeout(timeout_id, ended_at)

        self.assertEqual(self.store.count(), 0)
        self.assertEqual(self.store.timeout_count(), 1)
        self.assertEqual(self.store.bounds(), (started_at, ended_at))
        self.assertEqual(
            self.store.timeout_ranges(started_at, ended_at),
            [(started_at, ended_at, "timeout / 응답 없음")],
        )

        self.store.close()
        reopened = MeasurementStore(self.database_path)
        self.addCleanup(reopened.close)
        self.assertEqual(
            reopened.timeout_ranges(started_at, ended_at),
            [(started_at, ended_at, "timeout / 응답 없음")],
        )

    def test_existing_timeout_table_is_migrated_with_a_default_reason(self):
        database_path = Path(self.temporary_directory.name) / "legacy.sqlite3"
        with sqlite3.connect(database_path) as connection:
            connection.execute(
                "CREATE TABLE measurement_timeouts ("
                "id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, ended_at TEXT)"
            )
        store = MeasurementStore(database_path)
        self.addCleanup(store.close)
        started_at = self.first_time
        timeout_id = store.start_timeout(started_at)
        store.end_timeout(timeout_id, started_at + timedelta(seconds=2))

        self.assertEqual(
            store.timeout_ranges(started_at, started_at + timedelta(seconds=2)),
            [(started_at, started_at + timedelta(seconds=2), "timeout / 응답 없음")],
        )

    def test_timeout_reason_is_preserved_in_database_and_exports(self):
        started_at = self.first_time + timedelta(seconds=2)
        ended_at = self.first_time + timedelta(seconds=4)
        reason = "불완전하거나 너무 긴 측정 응답"
        timeout_id = self.store.start_timeout(started_at, reason)
        self.store.end_timeout(timeout_id, ended_at)
        self.store.flush()
        output_path = Path(self.temporary_directory.name) / "malformed.csv"

        self.assertEqual(
            self.store.timeout_ranges(started_at, ended_at),
            [(started_at, ended_at, reason)],
        )

        MeasurementStore.export_csv(self.database_path, output_path)

        with output_path.open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.reader(file))
        self.assertEqual(rows[1][2], reason)

    def test_long_range_plot_reads_minute_extrema_without_all_raw_rows(self):
        voltages = [float(index % 5) for index in range(120)]
        voltages[23] = -20.0
        voltages[87] = 50.0
        self.add_samples(voltages)

        with patch("measurement_store.RAW_PLOT_LIMIT", 8):
            plot_data = self.store.plot_range(
                self.first_time,
                self.first_time + timedelta(seconds=119),
                max_points=16,
            )

        self.assertLessEqual(len(plot_data), 16)
        self.assertIn((self.first_time + timedelta(seconds=23), -20.0), plot_data)
        self.assertIn((self.first_time + timedelta(seconds=87), 50.0), plot_data)

    def test_export_progress_counts_timeouts_and_finishes_after_file_exists(self):
        self.add_samples([1.25, 2.5])
        self.store.start_timeout(self.first_time + timedelta(seconds=3))
        self.store.flush()
        for kind in ("csv", "excel"):
            with self.subTest(kind=kind):
                output = Path(self.temporary_directory.name) / f"progress.{kind}"
                updates = []

                def progress(completed, total, phase):
                    updates.append((completed, total, phase))
                    if phase == "done":
                        self.assertTrue(output.exists())

                getattr(MeasurementStore, f"export_{kind}")(
                    self.database_path, output, progress_callback=progress
                )
                self.assertEqual(updates[0], (0, 3, "writing"))
                self.assertEqual(updates[-2], (3, 3, "finalizing"))
                self.assertEqual(updates[-1], (3, 3, "done"))

    def test_csv_export_streams_all_samples(self):
        self.add_samples([1.25, 2.5, 3.75])
        timeout_id = self.store.start_timeout(self.first_time + timedelta(seconds=3))
        self.store.end_timeout(timeout_id, self.first_time + timedelta(seconds=5))
        self.store.flush()
        output_path = Path(self.temporary_directory.name) / "result.csv"

        MeasurementStore.export_csv(self.database_path, output_path)

        with output_path.open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.reader(file))
        self.assertEqual(rows[0], ["시간", "전압 (V)", "상태", "종료 시간"])
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[2][1], "2.5")
        self.assertEqual(rows[4][1:], ["", "timeout / 응답 없음", "2026-11-24 13:30:05.000"])

    def test_excel_export_includes_timeout_as_a_blank_voltage_row(self):
        self.add_samples([1.25])
        timeout_id = self.store.start_timeout(self.first_time + timedelta(seconds=3))
        self.store.end_timeout(timeout_id, self.first_time + timedelta(seconds=5))
        self.store.flush()
        output_path = Path(self.temporary_directory.name) / "result.xlsx"

        MeasurementStore.export_excel(self.database_path, output_path)

        workbook = load_workbook(output_path, read_only=True)
        self.addCleanup(workbook.close)
        rows = list(workbook.active.iter_rows(values_only=True))
        self.assertEqual(rows[0], ("시간", "전압 (V)", "상태", "종료 시간"))
        self.assertEqual(rows[1][1], 1.25)
        self.assertIsNone(rows[1][2])
        self.assertEqual(
            rows[2][1:],
            (None, "timeout / 응답 없음", self.first_time + timedelta(seconds=5)),
        )

    def test_excel_export_splits_rows_across_sheets(self):
        self.add_samples([1.25, 2.5, 3.75, 4.0, 5.0])
        self.store.flush()
        output_path = Path(self.temporary_directory.name) / "result.xlsx"

        MeasurementStore.export_excel(
            self.database_path, output_path, max_rows_per_sheet=2
        )

        workbook = load_workbook(output_path, read_only=True)
        self.addCleanup(workbook.close)
        self.assertEqual(workbook.sheetnames, ["전압 측정", "전압 측정 2", "전압 측정 3"])
        row_counts = [sum(1 for _ in sheet.iter_rows()) for sheet in workbook.worksheets]
        self.assertEqual(row_counts, [3, 3, 2])


if __name__ == "__main__":
    unittest.main()
