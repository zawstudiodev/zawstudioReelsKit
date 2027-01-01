from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any

from live_support import LiveTestCase, run

EXTENSIONS = """basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=emailProtection
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid,issuer
"""
AUTHORITY_EXTENSIONS = """basicConstraints=critical,CA:TRUE
keyUsage=critical,keyCertSign,cRLSign
subjectKeyIdentifier=hash
"""


@unittest.skipUnless(shutil.which("c2patool") and shutil.which("openssl"), "needs c2patool and openssl")
class LiveSignTest(LiveTestCase):
    """Sign with a throwaway certificate and let c2patool, as a separate program, read the result."""

    def setUp(self) -> None:
        super().setUp()
        self.keys = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="reels-keys-")))

    def openssl(self, *arguments: str) -> None:
        result = run("openssl", *arguments, cwd=self.keys)
        self.assertEqual(result.returncode, 0, result.stderr)

    def certificate(self) -> None:
        for name in ("ca", "leaf"):
            self.openssl("genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256", "-out", f"{name}.key")
        (self.keys / "ca.cnf").write_text(AUTHORITY_EXTENSIONS, encoding="utf-8")
        self.openssl("req", "-new", "-key", "ca.key", "-subj", "/CN=Test CA/O=Test", "-out", "ca.csr")
        self.openssl("x509", "-req", "-in", "ca.csr", "-signkey", "ca.key", "-extfile", "ca.cnf", "-out", "ca.pem")
        self.openssl("req", "-new", "-key", "leaf.key", "-subj", "/CN=Test Signer/O=Test", "-out", "leaf.csr")
        (self.keys / "ext.cnf").write_text(EXTENSIONS, encoding="utf-8")
        signing = ("-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-extfile", "ext.cnf")
        self.openssl("x509", "-req", "-in", "leaf.csr", *signing, "-out", "leaf.pem")
        chain = b"".join((self.keys / name).read_bytes() for name in ("leaf.pem", "ca.pem"))
        (self.keys / "chain.pem").write_bytes(chain)

    def signed(self, *options: str) -> Path:
        film = self.root / "film.mp4"
        sources = ("-f", "lavfi", "-i", "testsrc2=s=360x640:r=30:d=1", "-f", "lavfi", "-i", "sine=d=1")
        made = run("ffmpeg", "-v", "error", "-y", *sources, "-c:v", "libx264", "-pix_fmt", "yuv420p", film)
        self.assertEqual(made.returncode, 0, made.stderr)
        certificate = ("--cert", self.keys / "chain.pem", "--key", self.keys / "leaf.key")
        self.reels("sign", film, *certificate, *options)
        return film.with_name("film.signed.mp4")

    def report(self, film: Path, *trust: str) -> dict[str, Any]:
        result = run("c2patool", film, *trust, cwd=self.keys)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)  # type: ignore[no-any-return]

    def source_type(self, report: dict[str, Any]) -> str:
        assertions = report["manifests"][report["active_manifest"]]["assertions"]
        actions = next(found["data"]["actions"] for found in assertions if found["label"].startswith("c2pa.actions"))
        return str(actions[0]["digitalSourceType"]).rsplit("/", 1)[-1]

    def assert_verified(self, film: Path, source: str) -> None:
        report = self.report(film)
        self.assertEqual(report["validation_state"], "Valid", report)
        self.assertEqual(self.source_type(report), source)
        trusted = self.report(film, "trust", "--trust_anchors", "ca.pem")
        self.assertEqual(trusted["validation_state"], "Trusted", trusted)

    def test_a_film_without_ai_material_is_verified(self) -> None:
        self.certificate()
        self.assert_verified(self.signed(), "composite")

    def test_a_film_with_ai_material_is_verified_and_says_so(self) -> None:
        self.certificate()
        picture = self.root / "work/assets/photo/face.png"
        picture.parent.mkdir(parents=True, exist_ok=True)
        picture.write_bytes(b"picture")
        record = {"id": "face", "kind": "photo", "path": "photo/face.png", "license": "own", "source": ""}
        record |= {"sha256": "0" * 64, "origin": "ai-generated", "tool": "Tool"}
        self.write("work/assets/manifest.json", {"version": 1, "assets": [record]})
        self.write("work/projects/a/data/film.json", {"logo": "work/assets/photo/face.png"})
        self.write("work/projects/a/data/reel.json", {})
        signed = self.signed("--project", "work/projects/a")
        self.assert_verified(signed, "compositeWithTrainedAlgorithmicMedia")
