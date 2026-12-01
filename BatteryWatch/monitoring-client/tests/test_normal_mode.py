"""Offline checks for independent mode and multi-instance profile selection."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
import monitor

APP = QApplication.instance() or QApplication([])


class NormalModeTests(unittest.TestCase):
    def test_existing_and_new_profiles_allow_normal_in_second_instance(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(QMessageBox, 'exec', return_value=QMessageBox.Ok):
            Path(folder, 'test.ini').write_text('[General]\nsite=test\n', encoding='utf-8')
            dialog = monitor.ProfileDialog(folder, forced_slave=True)
            self.addCleanup(dialog.close)
            self.assertEqual([dialog.mode_combo.itemText(i) for i in range(dialog.mode_combo.count())], ['일반모드', 'Slave'])
            dialog.mode_combo.setCurrentText('일반모드')
            original_combo = dialog.mode_combo
            with patch.object(QDialog, 'exec', return_value=QDialog.Rejected):
                dialog.create_new_profile()
            self.assertIs(dialog.mode_combo, original_combo)
            self.assertEqual(dialog.new_mode_combo.currentText(), '일반모드')
            dialog.profile_list.setCurrentRow(0)
            dialog.accept_selection()
            self.assertEqual(dialog.selected_mode, '일반모드')

    def test_normal_mode_remains_independent_when_another_instance_exists(self):
        with tempfile.TemporaryDirectory() as folder:
            ui = monitor.BatteryMonitorUI(str(Path(folder, 'test.ini')), '일반모드', forced_slave=True)
            try:
                self.assertTrue(ui.is_normal)
                self.assertFalse(ui.is_master)
                self.assertFalse(ui.is_slave)
                self.assertIn('일반모드', ui.windowTitle())
                self.assertIn('3.2.12', ui.windowTitle())
                self.assertFalse(ui.btn_slave_list.isVisible())
                self.assertIsNone(getattr(ui, 'register_thread', None))
                self.assertIn('Trap', ui.trap_port_edit.toolTip())
                self.assertTrue(hasattr(ui, 'upload_controller'))
                ui.test_thread = Mock(system_name='test')
                ui.trap_port_edit.setText('1162')
                with patch.object(monitor, 'SNMPThread'), patch.object(monitor, 'SNMPTrapThread') as trap, patch.object(ui, 'show_auto_close_message'), patch.object(ui, 'show_initial_load_message'), patch.object(ui, 'start_slave_trap_listener') as slave:
                    ui.handle_connection_test(True, '')
                    self.assertEqual(trap.call_args.kwargs['port'], 1162)
                    trap.return_value.start.assert_called_once()
                    slave.assert_not_called()
                    self.assertEqual(int(ui.settings.value('trap_port')), 1162)
                ui.is_connected = False
                ui.snmp_thread = None
                ui.trap_thread = None
            finally:
                ui.close()
                APP.processEvents()
