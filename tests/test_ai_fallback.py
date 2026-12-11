import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from shezart.ui.main_window import Window
from shezart.models.project import Asset, Project


class FakeRoot:
    def after(self, delay, callback, *args):
        self.scheduled = (callback, args)


class TestAiFallback(unittest.TestCase):
    def make_window(self, project):
        window = Window.__new__(Window)
        window.root = FakeRoot()
        window.project = project
        window.auto_layout_button = Mock()
        window.status = Mock()
        return window

    def test_api_failure_runs_offline_and_finishes_without_completion_dialog(self):
        project = object()
        window = self.make_window(project)
        result = object()
        with (
            patch(
                "shezart.ui.main_window.auto_layout_with_gemini",
                side_effect=RuntimeError("rate limit"),
            ),
            patch(
                "shezart.ui.main_window.auto_layout_flat_artwork",
                return_value=result,
            ) as offline_layout,
            patch.object(window, "_finish_auto_layout") as finish_layout,
            patch("shezart.ui.main_window.messagebox.showerror") as showerror,
        ):
            window._run_ai_auto_layout(
                "reference.png",
                "output",
                "test-key",
                "graphics_only",
                200,
                300,
                project,
            )
            callback, args = window.root.scheduled
            callback(*args)

        offline_layout.assert_called_once_with(
            "reference.png",
            "output",
            200,
            300,
            content_mode="graphics_only",
        )
        finish_layout.assert_called_once_with(
            result,
            "Offline fallback",
            status_note="Gemini failed (rate limit); local fallback was used.",
            show_completion=False,
        )
        showerror.assert_not_called()

    def test_api_success_does_not_run_offline_fallback(self):
        project = object()
        window = self.make_window(project)
        result = object()
        with (
            patch(
                "shezart.ui.main_window.auto_layout_with_gemini",
                return_value=result,
            ),
            patch(
                "shezart.ui.main_window.auto_layout_flat_artwork",
            ) as offline_layout,
            patch.object(window, "_finish_auto_layout") as finish_layout,
        ):
            window._run_ai_auto_layout(
                "reference.png",
                "output",
                "test-key",
                "all",
                200,
                300,
                project,
            )
            callback, args = window.root.scheduled
            callback(*args)

        offline_layout.assert_not_called()
        finish_layout.assert_called_once_with(result, "Gemini online")

    def test_offline_failure_reports_both_errors(self):
        project = object()
        window = self.make_window(project)
        api_error = RuntimeError("API unavailable")
        offline_error = ValueError("could not detect panels")

        with patch("shezart.ui.main_window.messagebox.showerror") as showerror:
            window._finish_ai_auto_layout(None, api_error, offline_error, project)

        window.status.configure.assert_called_once_with(
            text="Gemini and offline auto-layout failed."
        )
        showerror.assert_called_once()
        self.assertIn("API unavailable", showerror.call_args.args[1])
        self.assertIn("could not detect panels", showerror.call_args.args[1])

    def test_finish_layout_keeps_reference_and_does_not_open_photoshop(self):
        project = Project(reference_image="reference.png")
        window = Window.__new__(Window)
        window.root = FakeRoot()
        window.project = project
        window.status = Mock()
        window.set_panel = Mock()
        window.refresh = Mock()
        result = SimpleNamespace(
            assets=[Asset(name="Front pattern", panel="FRONT")],
            output_dir="output",
            warnings=[],
        )

        with (
            patch("shezart.ui.main_window.export_to_photoshop") as export_psd,
            patch("shezart.ui.main_window.messagebox.showinfo"),
        ):
            window._finish_auto_layout(result, "Offline")

        self.assertEqual(project.reference_image, "reference.png")
        export_psd.assert_not_called()
        window.set_panel.assert_called_once_with("FRONT")


if __name__ == "__main__":
    unittest.main()
