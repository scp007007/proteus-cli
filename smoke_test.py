import json
from pathlib import Path
import subprocess
import sys
import tempfile

CLI = Path(__file__).resolve().with_name("proteus_cli.py")


def run(*args):
    proc = subprocess.run([sys.executable, "-I", "-S", "-X", "utf8", CLI, *args],
                          capture_output=True, encoding="utf8")
    if proc.returncode:
        raise RuntimeError(proc.stdout or proc.stderr)
    response = json.loads(proc.stdout)
    assert response["ok"], response
    return response["result"]


if __name__ == "__main__":
    assert run("info")["template_exists"], "Install the Proteus Rescap sample"
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "demo.pdsprj"
        run("create", project)
        run("add", project, "--dev", "AT89C52", "--ref", "U1",
            "--value", "12MHz", "--x", "0", "--y", "0")
        run("add", project, "--dev", "LM016L", "--ref", "LCD1",
            "--value", "LM016L", "--x", "12700000", "--y", "0")
        run("connect", project, "--pin1", "U1.P1.0/T2", "--pin2", "LCD1.D0")
        assert {p["ref"] for p in run("list", project)["components"]} == {"U1", "LCD1"}
        print("PASS: standalone CLI, project creation, device import, dotted pin, reopen")
