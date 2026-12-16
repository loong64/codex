"""Exercise Cargo V8 selection in the package builder."""

import hashlib
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from codex_package.v8 import RustyV8ArtifactPair, cargo_v8_env

GNU = "x86_64-unknown-linux-gnu"
PAIR = {
    "RUSTY_V8_ARCHIVE": "/path with spaces/v8.a",
    "RUSTY_V8_SRC_BINDING_PATH": "/path with spaces/binding.rs",
}
PAIR_WITH_DIGEST = {**PAIR, "RUSTY_V8_ARCHIVE_SHA256": "f" * 64}


class V8PackageTest(unittest.TestCase):
    def test_native_and_explicit_inputs_bypass_bazel(self):
        for override in ({"V8_FROM_SOURCE": "1"}, PAIR, PAIR_WITH_DIGEST):
            with (
                self.subTest(override=override),
                patch.dict(os.environ, override, clear=True),
            ):
                self.assertEqual(cargo_v8_env(GNU), {})

    def test_loongarch_uses_published_pair_with_archive_digest(self):
        with TemporaryDirectory() as directory:
            archive = Path(directory) / "v8.a.gz"
            archive.write_bytes(b"archive")
            binding = Path(directory) / "binding.rs"
            pair = RustyV8ArtifactPair(archive, binding)
            for libc in ("gnu", "musl"):
                target = f"loongarch64-unknown-linux-{libc}"
                with (
                    self.subTest(target=target),
                    patch.dict(os.environ, {}, clear=True),
                    patch("codex_package.v8.fetch_codex_v8_artifacts", return_value=pair) as fetch,
                    patch("codex_package.v8.build_cargo_v8.cargo_env") as bazel,
                ):
                    self.assertEqual(
                        cargo_v8_env(target),
                        {
                            "RUSTY_V8_ARCHIVE": str(archive),
                            "RUSTY_V8_SRC_BINDING_PATH": str(binding),
                            "RUSTY_V8_ARCHIVE_SHA256": hashlib.sha256(b"archive").hexdigest(),
                        },
                    )
                    fetch.assert_called_once_with(target)
                    bazel.assert_not_called()

    def test_other_targets_keep_upstream_bazel_selection(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch("codex_package.v8.build_cargo_v8.cargo_env", return_value=PAIR) as bazel,
        ):
            self.assertEqual(cargo_v8_env(GNU), PAIR)
            bazel.assert_called_once_with(GNU)

    def test_partial_override_or_skipped_archive_fails_before_build(self):
        for key in (
            "RUSTY_V8_ARCHIVE",
            "RUSTY_V8_SRC_BINDING_PATH",
            "RUSTY_V8_SKIP_DOWNLOAD",
        ):
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError, key):
                with patch.dict(os.environ, {key: "1"}, clear=True):
                    cargo_v8_env(GNU)


if __name__ == "__main__":
    unittest.main()
