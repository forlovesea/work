import queue
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import main
from matplotlib.backend_bases import MouseEvent
from matplotlib.backends.backend_agg import FigureCanvasAgg


class MeasurementIntervalTests(unittest.TestCase):
    def test_components_are_combined_as_milliseconds(self):
        self.assertEqual(main.measurement_interval_ms(0, 10, 0), 600_000)
        self.assertEqual(main.measurement_interval_ms(1, 2, 30_000), 3_750_000)

    def test_maximum_interval_is_supported(self):
        self.assertEqual(
            main.measurement_interval_ms(24, 60, 30_000),
            90_030_000,
        )

    def test_zero_and_out_of_range_components_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "0보다 커야"):
            main.measurement_interval_ms(0, 0, 0)

        for values in ((25, 0, 1), (0, 61, 1), (0, 0, 30_001)):
            with self.subTest(values=values):
                with self.assertRaises(ValueError):
                    main.measurement_interval_ms(*values)


class MeasurementStartTimeTests(unittest.TestCase):
    def test_start_time_uses_requested_display_format(self):
        started_at = datetime(2026, 12, 1, 17, 7, 30)

        self.assertEqual(
            main.format_measurement_start_time(started_at),
            "*측정 시작: 2026.12.01 17:07:30",
        )

    def test_missing_start_time_uses_placeholder(self):
        self.assertEqual(
            main.format_measurement_start_time(None),
            "*측정 시작: --",
        )


class DiskRecordingManagementTests(unittest.TestCase):
    def make_app(self):
        app = main.AgilentLogger.__new__(main.AgilentLogger)
        app.worker = None
        app.export_worker = None
        app.store = None
        app.root = Mock()
        app.status_var = Mock()
        app.disk_reset_button = Mock()
        app.recording_usage_after = None
        app.history_update_after = None
        app.samples = []
        app.reset_measurement_statistics = Mock()
        app.measurement_started_at = None
        app.measurement_stopped_at = None
        app.measurement_start_time_var = Mock()
        app.update_elapsed_time = Mock()
        app.follow_live = True
        app.user_view_span = None
        app.view_start = None
        app.view_end = None
        app.storage_error_reported = False
        app.storage_error_message = None
        app.update_chart = Mock()
        app.process_events = Mock()
        return app

    def test_recording_files_only_includes_app_database_and_sidecars(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)
            expected = {
                directory / "Agilent34401A_1.sqlite3",
                directory / "Agilent34401A_1.sqlite3-wal",
                directory / "Agilent34401A_1.sqlite3-shm",
            }
            for path in expected:
                path.write_bytes(b"data")
            (directory / "other.sqlite3").write_bytes(b"keep")
            (directory / "Agilent34401A_notes.txt").write_bytes(b"keep")

            self.assertEqual(set(main.recording_data_files(directory)), expected)
            self.assertEqual(main.format_data_size(1023), "1023 B")
            self.assertEqual(main.format_data_size(1024), "1.0 KB")

    def test_reset_is_blocked_while_measurement_or_export_is_running(self):
        for field in ("worker", "export_worker"):
            with self.subTest(field=field):
                app = self.make_app()
                setattr(app, field, SimpleNamespace(is_alive=lambda: True))
                with patch.object(main.messagebox, "showwarning") as showwarning:
                    app.clear_disk_data()

                showwarning.assert_called_once()
                app.process_events.assert_not_called()

    def test_canceling_reset_preserves_recording_files(self):
        app = self.make_app()
        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)
            recording = directory / "Agilent34401A_1.sqlite3"
            recording.write_bytes(b"recording")
            with (
                patch.object(main, "get_recording_directory", return_value=directory),
                patch.object(main.messagebox, "askyesno", return_value=False),
            ):
                app.clear_disk_data()

            self.assertTrue(recording.exists())
            app.update_chart.assert_not_called()

    def test_confirmed_reset_deletes_only_app_recording_files(self):
        app = self.make_app()
        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)
            recording = directory / "Agilent34401A_1.sqlite3"
            unrelated = directory / "customer_data.sqlite3"
            recording.write_bytes(b"recording")
            unrelated.write_bytes(b"keep")
            with (
                patch.object(main, "get_recording_directory", return_value=directory),
                patch.object(main.messagebox, "askyesno", return_value=True),
            ):
                app.clear_disk_data()

            self.assertFalse(recording.exists())
            self.assertTrue(unrelated.exists())
            app.reset_measurement_statistics.assert_called_once()
            app.update_chart.assert_called_once()

    def test_reset_refuses_sqlite_sidecars_from_another_instance(self):
        app = self.make_app()
        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)
            recording = directory / "Agilent34401A_1.sqlite3"
            sidecar = directory / "Agilent34401A_1.sqlite3-wal"
            recording.write_bytes(b"recording")
            sidecar.write_bytes(b"active")
            with (
                patch.object(main, "get_recording_directory", return_value=directory),
                patch.object(main.messagebox, "showwarning") as showwarning,
                patch.object(main.messagebox, "askyesno") as askyesno,
            ):
                app.clear_disk_data()

            self.assertTrue(recording.exists())
            self.assertTrue(sidecar.exists())
            showwarning.assert_called_once()
            askyesno.assert_not_called()


class FakeInstrument:
    def __init__(
        self, response, stop_event, stop_on_response=True, stop_response=None
    ):
        self.responses = list(response) if isinstance(response, (list, tuple)) else [response]
        self.stop_event = stop_event
        self.stop_on_response = stop_on_response
        self.stop_response = stop_response
        self.commands = []
        self.input_buffer_resets = 0

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def write(self, data):
        self.commands.append(data)
        return len(data)

    def flush(self):
        pass

    def reset_input_buffer(self):
        self.input_buffer_resets += 1

    def readline(self, size=-1):
        response = self.responses.pop(0) if self.responses else b""
        if response and (
            self.stop_on_response or response == self.stop_response
        ):
            self.stop_event.set()
        return response


class RawSerialDataTests(unittest.TestCase):
    def test_invalid_measurements_stop_without_emitting_samples(self):
        for response in (b"nan\n", b"inf\n", b"1e999\n", b"1.23"):
            with self.subTest(response=response), self.assertLogs(main.LOGGER, "ERROR"):
                _, events, _ = self.run_measurement(response)
            self.assertFalse(any(event == "sample" for event, _ in events))
            self.assertTrue(any(event == "error" for event, _ in events))
            self.assertEqual(events[-1], ("stopped", None))

    def test_event_failure_stops_worker_and_keeps_polling(self):
        app = self.make_logger()
        app.root = Mock()
        app.status_var = Mock()
        app._process_events = Mock(side_effect=ValueError("chart failure"))
        with self.assertLogs(main.LOGGER, "ERROR"):
            app.process_events()
        self.assertTrue(app.stop_event.is_set())
        app.root.after.assert_called_once_with(100, app.process_events)

    def test_event_backlog_yields_to_ui(self):
        app = self.make_logger()
        app.root = Mock()
        app.status_var = Mock()
        app.disconnect_requested = False
        app.store = None
        app.update_elapsed_time = Mock()
        for _ in range(main.MAX_EVENTS_PER_TICK + 10):
            app.events.put(("status", "measuring"))
        app.process_events()
        self.assertEqual(app.events.qsize(), 10)
        self.assertEqual(app.status_var.set.call_count, main.MAX_EVENTS_PER_TICK)
        app.root.after.assert_called_once_with(100, app.process_events)

    def make_logger(self):
        logger = main.AgilentLogger.__new__(main.AgilentLogger)
        logger.events = queue.Queue()
        logger.stop_event = threading.Event()
        return logger

    def run_measurement(self, response, timeout_seconds=10, parity="없음"):
        logger = self.make_logger()
        instrument = FakeInstrument(response, logger.stop_event)
        with patch.object(main.serial, "Serial", return_value=instrument) as serial_factory:
            logger.measure("COM1", 9600, 1000, "없음", parity, timeout_seconds)
        events = []
        while not logger.events.empty():
            events.append(logger.events.get_nowait())
        return instrument, events, serial_factory

    def test_measurement_logs_exact_command_and_response_bytes(self):
        response = b"+1.23456789E+00\r\n"
        instrument, events, serial_factory = self.run_measurement(response)

        raw_events = [payload for event, payload in events if event == "raw"]
        self.assertIn(("TX", b"MEAS:VOLT:DC?\n"), raw_events)
        self.assertIn(("RX", response), raw_events)
        self.assertEqual(
            instrument.commands,
            [b"SYST:REM\n", b"MEAS:VOLT:DC?\n"],
        )
        self.assertIn(("TX", b"SYST:REM\n"), raw_events)
        self.assertEqual(serial_factory.call_args.kwargs["timeout"], 10)
        self.assertIn("0D 0A", main.format_raw_event("RX", response))
        self.assertIn(r"\r\n", main.format_raw_event("RX", response))
        samples = [payload for event, payload in events if event == "sample"]
        self.assertEqual(len(samples), 1)
        self.assertAlmostEqual(samples[0][1], 1.23456789)
        self.assertEqual(events[-1], ("stopped", None))

    def test_timeout_logs_empty_receive(self):
        _, events, serial_factory = self.run_measurement(b"", timeout_seconds=20)

        self.assertEqual(serial_factory.call_args.kwargs["timeout"], 20)
        self.assertIn(("raw", ("RX", b"")), events)
        self.assertTrue(any(event == "error" and "20초 동안" in payload for event, payload in events))

    def test_measurement_timeout_drains_interrupted_queries_and_retries(self):
        logger = self.make_logger()
        response = b"+1.76522660E+00\r\n"
        instrument = FakeInstrument(
            [
                b"",
                b'-410,"Query INTERRUPTED"\r\n',
                b'-410,"Query INTERRUPTED"\r\n',
                b'+0,"No error"\r\n',
                response,
            ],
            logger.stop_event,
            stop_on_response=False,
            stop_response=response,
        )

        logger._measure_with_instrument(instrument, "COM1", 1000, 10)

        self.assertEqual(
            instrument.commands,
            [
                b"SYST:REM\n",
                b"MEAS:VOLT:DC?\n",
                b"SYST:ERR?\n",
                b"SYST:ERR?\n",
                b"SYST:ERR?\n",
                b"SYST:REM\n",
                b"MEAS:VOLT:DC?\n",
            ],
        )
        events = list(logger.events.queue)
        self.assertEqual(
            [payload for event, payload in events if event == "sample"],
            [(unittest.mock.ANY, 1.76522660)],
        )
        self.assertIn(
            ("raw", ("RX", b'-410,"Query INTERRUPTED"\r\n')),
            events,
        )
        self.assertIn(
            ("raw", ("RX", b'+0,"No error"\r\n')),
            events,
        )

    def test_non_stop_measurement_continues_after_repeated_timeouts(self):
        logger = self.make_logger()
        response = b"+1.76522660E+00\r\n"
        responses = []
        for _ in range(main.MAX_MEASUREMENT_RECOVERY_ATTEMPTS + 1):
            responses.extend((b"", b'+0,"No error"\r\n'))
        responses.append(response)
        instrument = FakeInstrument(
            responses,
            logger.stop_event,
            stop_on_response=False,
            stop_response=response,
        )

        with patch.object(logger.stop_event, "wait", return_value=False):
            logger._measure_with_instrument(
                instrument, "COM1", 1000, 10, non_stop=True
            )

        events = list(logger.events.queue)
        self.assertEqual(
            [payload for event, payload in events if event == "sample"],
            [(unittest.mock.ANY, 1.76522660)],
        )
        self.assertEqual(
            [event for event, _ in events].count("timeout_start"), 1
        )
        self.assertEqual(
            [event for event, _ in events].count("timeout_end"), 1
        )
        self.assertEqual(
            instrument.commands.count(b"MEAS:VOLT:DC?\n"),
            main.MAX_MEASUREMENT_RECOVERY_ATTEMPTS + 2,
        )

    def test_non_stop_retries_when_error_queue_resynchronization_times_out(self):
        logger = self.make_logger()
        response = b"+1.76522660E+00\r\n"
        instrument = FakeInstrument(
            [b"", b"", b'+0,"No error"\r\n', response],
            logger.stop_event,
            stop_on_response=False,
            stop_response=response,
        )

        with patch.object(logger.stop_event, "wait", return_value=False):
            logger._measure_with_instrument(
                instrument, "COM1", 1000, 10, non_stop=True
            )

        self.assertEqual(instrument.commands.count(b"SYST:ERR?\n"), 2)
        self.assertEqual(
            len([event for event, _ in logger.events.queue if event == "sample"]),
            1,
        )

    def test_non_stop_recovers_from_incomplete_and_invalid_measurement_responses(self):
        good_response = b"+1.76522660E+00\r\n"
        invalid_responses = (
            b"1.23",
            b"1" * main.MAX_RESPONSE_BYTES,
            b"not-a-number\n",
            b"nan\n",
        )
        for invalid_response in invalid_responses:
            with self.subTest(invalid_response=invalid_response[:20]):
                logger = self.make_logger()
                instrument = FakeInstrument(
                    [invalid_response, b'+0,"No error"\r\n', good_response],
                    logger.stop_event,
                    stop_on_response=False,
                    stop_response=good_response,
                )
                with patch.object(logger.stop_event, "wait", return_value=False):
                    logger._measure_with_instrument(
                        instrument, "COM1", 1000, 10, non_stop=True
                    )

                events = list(logger.events.queue)
                self.assertEqual(
                    [payload for event, payload in events if event == "sample"],
                    [(unittest.mock.ANY, 1.76522660)],
                )
                self.assertEqual(
                    [event for event, _ in events].count("timeout_start"), 1
                )
                self.assertEqual(
                    [event for event, _ in events].count("timeout_end"), 1
                )
                self.assertFalse(any(event == "error" for event, _ in events))
                reason = next(
                    payload[1]
                    for event, payload in events
                    if event == "timeout_start"
                )
                self.assertEqual(
                    reason,
                    "불완전하거나 너무 긴 측정 응답"
                    if not invalid_response.endswith(b"\n")
                    else "유효하지 않은 측정 응답",
                )
                self.assertEqual(
                    instrument.input_buffer_resets,
                    int(len(invalid_response) >= main.MAX_RESPONSE_BYTES),
                )

    def test_measurement_uses_seven_bit_even_parity_when_selected(self):
        _, _, serial_factory = self.run_measurement(b"1.0\r\n", parity="짝수")

        self.assertEqual(serial_factory.call_args.kwargs["bytesize"], main.serial.SEVENBITS)
        self.assertEqual(serial_factory.call_args.kwargs["parity"], main.serial.PARITY_EVEN)

    def test_measurement_reuses_connected_serial_handle(self):
        logger = self.make_logger()
        instrument = FakeInstrument(b"1.0\r\n", logger.stop_event)
        logger.disconnect_requested = False

        with patch.object(main.serial, "Serial") as serial_factory:
            logger.measure("COM1", 9600, 1000, "없음", "없음", 10, instrument)

        serial_factory.assert_not_called()
        self.assertIn(("sample", unittest.mock.ANY), list(logger.events.queue))

    def test_error_queue_query_sends_command_and_logs_response(self):
        logger = self.make_logger()
        response = b'-113,"Undefined header"\r\n'
        instrument = FakeInstrument(response, logger.stop_event)
        with patch.object(main.serial, "Serial", return_value=instrument) as serial_factory:
            logger.read_error_queue("COM1", 9600, "없음", "없음", 10)

        events = []
        while not logger.events.empty():
            events.append(logger.events.get_nowait())
        self.assertEqual(instrument.commands, [b"SYST:ERR?\n"])
        self.assertEqual(serial_factory.call_args.kwargs["timeout"], 10)
        self.assertNotIn(("raw", ("TX", b"SYST:REM\n")), events)
        self.assertIn(("raw", ("TX", b"SYST:ERR?\n")), events)
        self.assertIn(("raw", ("RX", response)), events)
        self.assertIn(("status", '계측기 오류 큐 응답: -113,"Undefined header"'), events)
        self.assertEqual(events[-1], ("diagnostic_done", None))

    def test_even_parity_response_is_configured_for_error_queue_query(self):
        logger = self.make_logger()
        instrument = FakeInstrument(b"+513,\"RS-232 parity error\"\r\n", logger.stop_event)
        with patch.object(main.serial, "Serial", return_value=instrument) as serial_factory:
            logger.read_error_queue("COM1", 9600, "없음", "짝수", 10)

        self.assertEqual(serial_factory.call_args.kwargs["bytesize"], main.serial.SEVENBITS)
        self.assertEqual(serial_factory.call_args.kwargs["parity"], main.serial.PARITY_EVEN)


class MeasurementButtonStateTests(unittest.TestCase):
    def make_app(self):
        app = main.AgilentLogger.__new__(main.AgilentLogger)
        app.start_button = Mock()
        app.stop_button = Mock()
        return app

    def test_idle_state_shows_green_start_and_gray_disabled_stop(self):
        app = self.make_app()

        app.set_measurement_button_states(start_enabled=True, stop_enabled=False)

        app.start_button.configure.assert_called_once_with(
            state=main.tk.NORMAL,
            background=main.START_BUTTON_BACKGROUND,
            activebackground=main.START_BUTTON_ACTIVE_BACKGROUND,
        )
        app.stop_button.configure.assert_called_once_with(
            state=main.tk.DISABLED,
            background=main.DISABLED_BUTTON_BACKGROUND,
            activebackground=main.DISABLED_BUTTON_BACKGROUND,
        )

    def test_measuring_state_shows_gray_disabled_start_and_red_stop(self):
        app = self.make_app()

        app.set_measurement_button_states(start_enabled=False, stop_enabled=True)

        app.start_button.configure.assert_called_once_with(
            state=main.tk.DISABLED,
            background=main.DISABLED_BUTTON_BACKGROUND,
            activebackground=main.DISABLED_BUTTON_BACKGROUND,
        )
        app.stop_button.configure.assert_called_once_with(
            state=main.tk.NORMAL,
            background=main.STOP_BUTTON_BACKGROUND,
            activebackground=main.STOP_BUTTON_ACTIVE_BACKGROUND,
        )


class ConnectionControlTests(unittest.TestCase):
    def make_app(self):
        app = main.AgilentLogger.__new__(main.AgilentLogger)
        app.instrument = None
        app.connected_port = None
        app.disconnect_requested = False
        app.worker = None
        app.diagnostic_worker = None
        app.stop_event = threading.Event()
        app.measurement_started_at = None
        app.measurement_stopped_at = None
        app.elapsed_time_var = Mock()
        app.port_var = SimpleNamespace(get=lambda: "COM4")
        app.baud_var = SimpleNamespace(get=lambda: "9600")
        app.timeout_var = SimpleNamespace(get=lambda: "10")
        app.handshake_var = SimpleNamespace(get=lambda: "없음")
        app.parity_var = SimpleNamespace(get=lambda: "짝수")
        app.port_combo = Mock()
        app.port_refresh_button = Mock()
        app.baud_combo = Mock()
        app.handshake_combo = Mock()
        app.parity_combo = Mock()
        app.timeout_combo = Mock()
        app.connection_button = Mock()
        app.start_button = Mock()
        app.stop_button = Mock()
        app.error_query_button = Mock()
        app.status_var = Mock()
        return app

    def test_connect_button_opens_selected_port_and_toggles_to_disconnect(self):
        app = self.make_app()
        instrument = Mock()
        with patch.object(main.serial, "Serial", return_value=instrument) as serial_factory:
            app.toggle_connection()
            app.toggle_connection()

        self.assertEqual(app.connected_port, None)
        self.assertIsNone(app.instrument)
        serial_factory.assert_called_once_with(
            port="COM4",
            baudrate=9600,
            bytesize=main.serial.SEVENBITS,
            parity=main.serial.PARITY_EVEN,
            stopbits=main.serial.STOPBITS_ONE,
            timeout=10,
            write_timeout=10,
            xonxoff=False,
            rtscts=False,
            dsrdtr=False,
        )
        instrument.close.assert_called_once_with()
        app.connection_button.configure.assert_any_call(
            text="COM 연결 해제", state=main.tk.NORMAL
        )
        app.connection_button.configure.assert_any_call(
            text="COM 연결", state=main.tk.NORMAL
        )

    def test_disconnect_cancels_read_when_measurement_is_active(self):
        app = self.make_app()
        app.instrument = Mock()
        app.worker = Mock()
        app.worker.is_alive.return_value = True

        app.disconnect_serial()

        self.assertTrue(app.disconnect_requested)
        self.assertTrue(app.stop_event.is_set())
        app.instrument.cancel_read.assert_called_once_with()
        app.instrument.close.assert_not_called()
        app.connection_button.configure.assert_called_once_with(
            text="COM 해제 중...", state=main.tk.DISABLED
        )

    def test_disconnect_releases_port_after_measurement_stops(self):
        app = self.make_app()
        instrument = Mock()
        app.instrument = instrument
        app.connected_port = "COM4"
        app.disconnect_requested = True
        app.stop_event = threading.Event()
        app.events = queue.Queue()
        app.events.put(("stopped", None))
        app.store = None
        app.follow_live = False
        app.root = Mock()
        app.raw_text = Mock()
        app.set_serial_settings_state = Mock()

        app.process_events()

        instrument.close.assert_called_once_with()
        self.assertIsNone(app.instrument)
        self.assertIsNone(app.connected_port)
        app.connection_button.configure.assert_called_with(
            text="COM 연결", state=main.tk.NORMAL
        )


class RawLogCopyTests(unittest.TestCase):
    def make_logger(self, selected_text="selected log"):
        logger = main.AgilentLogger.__new__(main.AgilentLogger)
        logger.raw_text = unittest.mock.Mock()
        logger.raw_text.get.return_value = selected_text
        logger.root = unittest.mock.Mock()
        logger.status_var = unittest.mock.Mock()
        return logger

    def test_selected_raw_log_is_copied(self):
        logger = self.make_logger()

        logger.copy_raw_selection()

        logger.raw_text.get.assert_called_once_with(main.tk.SEL_FIRST, main.tk.SEL_LAST)
        logger.root.clipboard_clear.assert_called_once_with()
        logger.root.clipboard_append.assert_called_once_with("selected log")

    def test_all_raw_log_is_copied(self):
        logger = self.make_logger("complete raw log")

        logger.copy_all_raw_log()

        logger.raw_text.get.assert_called_once_with("1.0", "end-1c")
        logger.root.clipboard_clear.assert_called_once_with()
        logger.root.clipboard_append.assert_called_once_with("complete raw log")

    def test_copy_without_selection_reports_status(self):
        logger = self.make_logger()
        logger.raw_text.get.side_effect = main.tk.TclError("no selection")

        logger.copy_raw_selection()

        logger.root.clipboard_append.assert_not_called()
        logger.status_var.set.assert_called_once_with("복사할 원시 로그를 먼저 선택하세요.")


class ChartUpdateTests(unittest.TestCase):
    def make_app(self, samples):
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        store = main.MeasurementStore(Path(temporary_directory.name) / "measurements.sqlite3")
        self.addCleanup(store.close)
        for timestamp, voltage in samples:
            store.append(timestamp, voltage)
        store.flush()

        app = main.AgilentLogger.__new__(main.AgilentLogger)
        app.store = store
        app.samples = []
        app.sample_count = len(samples)
        app.voltage_precision = 3
        app.follow_live = True
        app.user_view_span = None
        app.view_start = None
        app.view_end = None
        app.history_update_after = None
        app.chart_pointer = None
        app.active_timeout_id = None
        app.timeout_ranges = []
        app.timeout_patches = []
        app.root = Mock()
        app.history_scrollbar = Mock()
        app.figure = main.Figure(figsize=(4, 3), dpi=100)
        app.axes = app.figure.add_subplot(111)
        app.axes.xaxis_date()
        app.date_locator = main.AutoDateLocator(minticks=3, maxticks=8)
        app.axes.xaxis.set_major_locator(app.date_locator)
        app.axes.xaxis.set_major_formatter(main.ConciseDateFormatter(app.date_locator))
        app.line, = app.axes.plot([], [], marker="o")
        app.annotation = app.axes.annotate(
            "", xy=(0, 0), xytext=(10, 10), textcoords="offset points", visible=False
        )
        app.canvas = FigureCanvasAgg(app.figure)
        app.update_chart()
        return app

    def test_chart_scales_to_measurement_time_and_voltage(self):
        first_time = datetime(2026, 11, 24, 13, 30, 0)
        app = self.make_app([
            (first_time, 1.7694),
            (first_time + timedelta(seconds=1), 1.7698),
        ])

        app.update_chart()

        x_min, x_max = app.axes.get_xlim()
        y_min, y_max = app.axes.get_ylim()
        self.assertLess(x_max - x_min, 3 / 86400)
        self.assertLess(y_min, 1.769)
        self.assertGreater(y_max, 1.77)
        self.assertEqual(list(app.line.get_ydata()), [1.769, 1.77])
        self.assertEqual([sample[1] for sample in app.samples], [1.7694, 1.7698])
        self.assertEqual(app.axes.yaxis.get_offset_text().get_text(), "")
        tick_labels = [label.get_text() for label in app.axes.get_yticklabels()]
        self.assertTrue(any(label.startswith("1.769") for label in tick_labels))

    def test_voltage_precision_rounds_graph_without_rounding_samples(self):
        first_time = datetime(2026, 11, 24, 13, 30, 0)
        app = self.make_app([
            (first_time, 1.7694),
            (first_time + timedelta(seconds=1), 1.7698),
        ])
        for precision in (0, 1, 2, 3):
            app.voltage_precision = precision
            app.update_chart()
            tick_labels = [label.get_text() for label in app.axes.get_yticklabels()]
            self.assertTrue(tick_labels)
            self.assertEqual(
                list(app.line.get_ydata()),
                [round(1.7694, precision), round(1.7698, precision)],
            )
            if precision == 0:
                self.assertTrue(all("." not in label for label in tick_labels))
            else:
                self.assertTrue(
                    all(
                        "." in label
                        and len(label.rsplit(".", 1)[1]) == precision
                        for label in tick_labels
                    )
                )
            self.assertEqual([sample[1] for sample in app.samples], [1.7694, 1.7698])

    def test_voltage_readouts_track_run_statistics_and_selected_precision(self):
        app = main.AgilentLogger.__new__(main.AgilentLogger)
        app.sample_count = 0
        app.voltage_precision = 2
        app.current_voltage = None
        app.minimum_voltage = None
        app.maximum_voltage = None
        app.average_voltage = None
        app.current_voltage_var = Mock()
        app.maximum_voltage_var = Mock()
        app.minimum_voltage_var = Mock()
        app.voltage_range_var = Mock()
        app.average_voltage_var = Mock()

        app.update_voltage_readouts()
        app.current_voltage_var.set.assert_called_with("현재 전압: --V")
        app.maximum_voltage_var.set.assert_called_with(" Max: -- V")
        app.minimum_voltage_var.set.assert_called_with(" Min: -- V")
        app.voltage_range_var.set.assert_called_with(" Diff: -- V")
        app.average_voltage_var.set.assert_called_with(" Avg: -- V")

        for voltage in (1.234, 2.345, 1.876):
            app.update_measurement_statistics(voltage)

        app.current_voltage_var.set.assert_called_with("현재 전압: 1.88V")
        app.maximum_voltage_var.set.assert_called_with(" Max: 2.35 V")
        app.minimum_voltage_var.set.assert_called_with(" Min: 1.23 V")
        app.voltage_range_var.set.assert_called_with(" Diff: 1.11 V")
        app.average_voltage_var.set.assert_called_with(" Avg: 1.82 V")

    def test_elapsed_time_uses_hours_minutes_seconds_and_freezes_at_stop(self):
        app = main.AgilentLogger.__new__(main.AgilentLogger)
        app.measurement_started_at = 100.0
        app.measurement_stopped_at = None
        app.elapsed_time_var = Mock()

        with patch.object(main.time, "monotonic", return_value=3761.9):
            app.update_elapsed_time()
        app.elapsed_time_var.set.assert_called_with(
            "*Elapsed Time: 1 hour 1 min 1 sec"
        )

        app.measurement_stopped_at = 159.9
        with patch.object(main.time, "monotonic", return_value=9000.0):
            app.update_elapsed_time()
        app.elapsed_time_var.set.assert_called_with(
            "*Elapsed Time: 0 hour 0 min 59 sec"
        )

    def test_hovering_a_point_shows_timestamp_and_voltage(self):
        first_time = datetime(2026, 11, 24, 13, 30, 0)
        app = self.make_app(
            [(first_time, 1.7694), (first_time + timedelta(seconds=1), 1.7698)]
        )

        x, y = app.axes.transData.transform((main.date2num(first_time), 1.769))
        event = MouseEvent("motion_notify_event", app.canvas, x, y)
        app.on_chart_motion(event)

        self.assertTrue(app.annotation.get_visible())
        self.assertIn("1.769 V", app.annotation.get_text())
        self.assertIn("2026-11-24 13:30:00", app.annotation.get_text())

    def test_timeout_interval_is_shaded_and_hovered_as_no_response(self):
        first_time = datetime(2026, 11, 24, 13, 30, 0)
        app = self.make_app(
            [(first_time, 1.0), (first_time + timedelta(seconds=2), 2.0)]
        )
        timeout_start = first_time + timedelta(milliseconds=500)
        timeout_end = first_time + timedelta(milliseconds=1500)
        timeout_id = app.store.start_timeout(timeout_start)
        app.store.end_timeout(timeout_id, timeout_end)

        app.update_chart()

        self.assertEqual(len(app.timeout_patches), 1)
        x, y = app.axes.transData.transform(
            (main.date2num(first_time + timedelta(seconds=1)), 1.5)
        )
        app.on_chart_motion(MouseEvent("motion_notify_event", app.canvas, x, y))

        self.assertTrue(app.annotation.get_visible())
        self.assertIn("timeout", app.annotation.get_text())
        self.assertIn("계측기 응답 없음", app.annotation.get_text())

    def test_hovering_a_malformed_response_gap_shows_its_reason(self):
        first_time = datetime(2026, 11, 24, 13, 30, 0)
        app = self.make_app(
            [(first_time, 1.0), (first_time + timedelta(seconds=2), 2.0)]
        )
        timeout_start = first_time + timedelta(milliseconds=500)
        timeout_end = first_time + timedelta(milliseconds=1500)
        timeout_id = app.store.start_timeout(
            timeout_start, "불완전하거나 너무 긴 측정 응답"
        )
        app.store.end_timeout(timeout_id, timeout_end)
        app.update_chart()

        x, y = app.axes.transData.transform(
            (main.date2num(first_time + timedelta(seconds=1)), 1.5)
        )
        app.on_chart_motion(MouseEvent("motion_notify_event", app.canvas, x, y))

        self.assertIn("계측기 응답 오류", app.annotation.get_text())
        self.assertIn("불완전하거나 너무 긴 측정 응답", app.annotation.get_text())

    def test_timeout_only_recording_is_visible_without_voltage_samples(self):
        app = self.make_app([])
        started_at = datetime(2026, 11, 24, 13, 30, 0)
        timeout_id = app.store.start_timeout(started_at)
        app.store.end_timeout(timeout_id, started_at + timedelta(seconds=2))

        app.update_chart()

        self.assertEqual(app.samples, [])
        self.assertEqual(len(app.timeout_patches), 1)

    def test_empty_chart_after_clearing_data_resets_time_and_voltage_ticks(self):
        first_time = datetime(2026, 11, 24, 13, 30, 0)
        app = self.make_app([(first_time, 1.234), (first_time + timedelta(seconds=1), 1.235)])
        app.empty_chart_label = app.axes.text(
            0.5,
            0.5,
            "측정 데이터 없음",
            transform=app.axes.transAxes,
            visible=False,
        )
        app.store = None

        app.update_chart()

        x_min, x_max = app.axes.get_xlim()
        y_tick_labels = app.axes.get_yticklabels()
        self.assertNotEqual(main.num2date(x_min).year, 1970)
        self.assertLess(x_max - x_min, 2 / 86400)
        self.assertLessEqual(len(y_tick_labels), 8)
        self.assertTrue(app.empty_chart_label.get_visible())

    def test_measurement_status_uses_selected_precision(self):
        app = main.AgilentLogger.__new__(main.AgilentLogger)
        app.events = queue.Queue()
        timestamp = datetime(2026, 11, 24, 13, 30, 0)
        app.events.put(("sample", (timestamp, 1.7652266)))
        app.store = SimpleNamespace(
            append=Mock(),
            path=Path("recording.sqlite3"),
        )
        app.storage_error_reported = False
        app.follow_live = False
        app.sample_count = 0
        app.status_var = Mock()
        app.root = Mock()
        app.raw_text = Mock()
        app.update_measurement_statistics = Mock()
        app.update_history_scrollbar = Mock()
        app.voltage_precision = 2
        app.measurement_started_at = None
        app.measurement_stopped_at = None
        app.elapsed_time_var = Mock()

        app.process_events()

        app.store.append.assert_called_once_with(timestamp, 1.7652266)
        app.status_var.set.assert_any_call(
            "측정 중 | 2026-11-24 13:30:00 | 1.77 V | 0개 | 기록: recording.sqlite3"
        )

    def test_wheel_zoom_changes_time_range_and_rescales_voltage(self):
        first_time = datetime(2026, 11, 24, 13, 30, 0)
        app = self.make_app([
            (first_time, 1.0),
            (first_time + timedelta(seconds=1), 2.0),
            (first_time + timedelta(seconds=2), 5.0),
        ])
        original_span = app.axes.get_xlim()[1] - app.axes.get_xlim()[0]
        event = SimpleNamespace(
            inaxes=app.axes,
            xdata=main.date2num(first_time),
            button="up",
            step=1,
        )

        app.on_chart_scroll(event)
        app.on_chart_scroll(event)

        x_min, x_max = app.axes.get_xlim()
        y_min, y_max = app.axes.get_ylim()
        self.assertLess(x_max - x_min, original_span)
        self.assertLessEqual(y_max, 5.0)
        self.assertLessEqual(y_min, 1.0)

        event.step = -1
        event.button = "down"
        app.on_chart_scroll(event)
        app.on_chart_scroll(event)
        restored_span = app.axes.get_xlim()[1] - app.axes.get_xlim()[0]
        self.assertAlmostEqual(restored_span, original_span)
        self.assertGreaterEqual(app.axes.get_ylim()[1], 5.0)

    def test_horizontal_scrollbar_displays_earlier_measurements(self):
        first_time = datetime(2026, 11, 24, 13, 30, 0)
        app = self.make_app(
            [
                (first_time + timedelta(seconds=index), float(index))
                for index in range(100)
            ]
        )
        app.user_view_span = 10 / 86400
        app.update_chart()

        app.on_history_scroll("moveto", "0")
        app.render_history_view()

        self.assertFalse(app.follow_live)
        self.assertEqual(app.samples[0][0], first_time)
        self.assertLessEqual(app.samples[-1][0], first_time + timedelta(seconds=10))


if __name__ == "__main__":
    unittest.main()
