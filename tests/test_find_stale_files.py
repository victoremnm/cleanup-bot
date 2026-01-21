"""Tests for find_stale_files.py."""

import json
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

# Add scripts directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from find_stale_files import (
    find_stale_files,
    get_file_last_modified,
    main,
    should_exclude,
)


class TestShouldExclude:
    """Tests for should_exclude function."""

    def test_excludes_matching_path(self):
        """Should return True when path contains exclusion pattern."""
        filepath = Path("project/.venv/lib/package.py")
        assert should_exclude(filepath, [".venv"]) is True

    def test_excludes_node_modules(self):
        """Should exclude node_modules directory."""
        filepath = Path("app/node_modules/lodash/index.js")
        assert should_exclude(filepath, ["node_modules"]) is True

    def test_excludes_target_directory(self):
        """Should exclude Rust target directory."""
        filepath = Path("rust-project/target/debug/main.rs")
        assert should_exclude(filepath, ["target"]) is True

    def test_does_not_exclude_valid_path(self):
        """Should return False when path doesn't match any exclusions."""
        filepath = Path("src/main.py")
        assert should_exclude(filepath, [".venv", "node_modules"]) is False

    def test_empty_exclusion_list(self):
        """Should return False with empty exclusion list."""
        filepath = Path("any/path/file.py")
        assert should_exclude(filepath, []) is False

    def test_multiple_exclusions_match_any(self):
        """Should return True if any exclusion pattern matches."""
        filepath = Path("project/__pycache__/module.pyc")
        assert should_exclude(filepath, [".venv", "__pycache__", "target"]) is True


class TestGetFileLastModified:
    """Tests for get_file_last_modified function."""

    @patch("subprocess.run")
    def test_returns_datetime_for_valid_file(self, mock_run):
        """Should return datetime when git returns valid timestamp."""
        # Mock git returning a timestamp
        timestamp = int(datetime(2024, 1, 15, 12, 0, 0).timestamp())
        mock_run.return_value = MagicMock(
            stdout=f"{timestamp}\n",
            returncode=0,
        )

        result = get_file_last_modified("test.py")

        assert result is not None
        assert isinstance(result, datetime)
        mock_run.assert_called_once()

    @patch("subprocess.run")
    def test_returns_none_for_untracked_file(self, mock_run):
        """Should return None when git returns empty output."""
        mock_run.return_value = MagicMock(stdout="", returncode=0)

        result = get_file_last_modified("untracked.py")

        assert result is None

    @patch("subprocess.run")
    def test_returns_none_on_subprocess_error(self, mock_run):
        """Should return None when subprocess raises error."""
        mock_run.side_effect = subprocess.SubprocessError("Git error")

        result = get_file_last_modified("error.py")

        assert result is None

    @patch("subprocess.run")
    def test_returns_none_on_invalid_timestamp(self, mock_run):
        """Should return None when timestamp is invalid."""
        mock_run.return_value = MagicMock(stdout="not-a-number\n", returncode=0)

        result = get_file_last_modified("bad.py")

        assert result is None


class TestFindStaleFiles:
    """Tests for find_stale_files function."""

    def test_default_patterns(self):
        """Should use default patterns when none provided."""
        with patch("find_stale_files.get_file_last_modified", return_value=None):
            result = find_stale_files(path=".", days=365)
            # Should complete without error
            assert isinstance(result, list)

    def test_returns_empty_list_when_no_stale_files(self):
        """Should return empty list when all files are recent."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a test file
            test_file = Path(tmpdir) / "test.py"
            test_file.write_text("# test")

            # Mock git returning recent timestamp
            recent_time = datetime.now() - timedelta(days=10)
            with patch(
                "find_stale_files.get_file_last_modified",
                return_value=recent_time,
            ):
                result = find_stale_files(
                    path=tmpdir,
                    days=365,
                    patterns=["*.py"],
                )
                assert result == []

    def test_finds_stale_files(self):
        """Should find files older than threshold."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create test files
            test_file = Path(tmpdir) / "old.py"
            test_file.write_text("# old file")

            # Mock git returning old timestamp
            old_time = datetime.now() - timedelta(days=400)
            with patch(
                "find_stale_files.get_file_last_modified",
                return_value=old_time,
            ):
                result = find_stale_files(
                    path=tmpdir,
                    days=365,
                    patterns=["*.py"],
                )
                assert len(result) == 1
                filepath, days_stale = result[0]
                assert "old.py" in filepath
                assert days_stale >= 400

    def test_excludes_specified_paths(self):
        """Should not include files in excluded directories."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create file in excluded directory
            venv_dir = Path(tmpdir) / ".venv"
            venv_dir.mkdir()
            (venv_dir / "package.py").write_text("# venv file")

            # Create file outside excluded directory
            src_file = Path(tmpdir) / "main.py"
            src_file.write_text("# main file")

            old_time = datetime.now() - timedelta(days=400)
            with patch(
                "find_stale_files.get_file_last_modified",
                return_value=old_time,
            ):
                result = find_stale_files(
                    path=tmpdir,
                    days=365,
                    patterns=["*.py"],
                    exclude=[".venv"],
                )
                # Should only find main.py, not the one in .venv
                assert len(result) == 1
                assert "main.py" in result[0][0]

    def test_sorts_by_staleness_descending(self):
        """Should sort results with most stale files first."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create test files
            (Path(tmpdir) / "newer.py").write_text("# newer")
            (Path(tmpdir) / "older.py").write_text("# older")

            # Use fixed reference time to avoid timing issues
            now = datetime.now()

            def mock_get_last_modified(filepath):
                if "older" in filepath:
                    return now - timedelta(days=500)
                return now - timedelta(days=400)

            with patch(
                "find_stale_files.get_file_last_modified",
                side_effect=mock_get_last_modified,
            ):
                result = find_stale_files(
                    path=tmpdir,
                    days=365,
                    patterns=["*.py"],
                )
                assert len(result) == 2
                # First should be most stale (older.py)
                assert "older.py" in result[0][0]
                assert "newer.py" in result[1][0]
                # Verify ordering by staleness
                assert result[0][1] >= result[1][1]


class TestMain:
    """Tests for main CLI function."""

    def test_returns_zero_when_no_stale_files(self):
        """Should return 0 when no stale files found."""
        with patch("find_stale_files.find_stale_files", return_value=[]):
            with patch("sys.argv", ["find_stale_files.py", "365"]):
                result = main()
                assert result == 0

    def test_returns_one_when_stale_files_found(self):
        """Should return 1 when stale files are found."""
        stale = [("old.py", 400)]
        with patch("find_stale_files.find_stale_files", return_value=stale):
            with patch("sys.argv", ["find_stale_files.py", "365"]):
                result = main()
                assert result == 1

    def test_json_output_format(self, capsys):
        """Should output valid JSON when --json flag is used."""
        stale = [("old.py", 400), ("ancient.py", 600)]
        with patch("find_stale_files.find_stale_files", return_value=stale):
            with patch("sys.argv", ["find_stale_files.py", "365", "--json"]):
                main()
                captured = capsys.readouterr()
                output = json.loads(captured.out)
                assert len(output) == 2
                assert output[0]["file"] == "old.py"
                assert output[0]["days_stale"] == 400

    def test_accepts_custom_patterns(self):
        """Should pass custom patterns to find_stale_files."""
        with patch("find_stale_files.find_stale_files") as mock_find:
            mock_find.return_value = []
            with patch(
                "sys.argv",
                ["find_stale_files.py", "--patterns", "*.rs,*.toml"],
            ):
                main()
                call_kwargs = mock_find.call_args.kwargs
                assert "*.rs" in call_kwargs["patterns"]
                assert "*.toml" in call_kwargs["patterns"]

    def test_accepts_custom_exclude(self):
        """Should pass custom exclude paths to find_stale_files."""
        with patch("find_stale_files.find_stale_files") as mock_find:
            mock_find.return_value = []
            with patch(
                "sys.argv",
                ["find_stale_files.py", "--exclude", "dist,build"],
            ):
                main()
                call_kwargs = mock_find.call_args.kwargs
                assert "dist" in call_kwargs["exclude"]
                assert "build" in call_kwargs["exclude"]

    def test_accepts_custom_path(self):
        """Should pass custom root path to find_stale_files."""
        with patch("find_stale_files.find_stale_files") as mock_find:
            mock_find.return_value = []
            with patch(
                "sys.argv",
                ["find_stale_files.py", "--path", "/custom/path"],
            ):
                main()
                call_kwargs = mock_find.call_args.kwargs
                assert call_kwargs["path"] == "/custom/path"
