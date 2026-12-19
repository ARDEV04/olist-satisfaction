"""Fixtures: a throw-away Streamlit server, a headless Chrome per test, and a screenshot when a test fails.

pytest ui_tests                      # starts the app itself on a free port
UI_BASE_URL=https://your.app pytest ui_tests   # runs the same tests against a deployed copy
CHROMEDRIVER=/path/to/chromedriver pytest ui_tests   # only needed offline; Selenium Manager finds one otherwise
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.service import Service

from ui_tests.pages.dashboard import DashboardPage

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = Path(__file__).resolve().parent / "artifacts"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def base_url():
    remote = os.environ.get("UI_BASE_URL")
    if remote:
        yield remote
        return
    port = _free_port()
    log = ARTIFACTS / "streamlit.log"
    ARTIFACTS.mkdir(exist_ok=True)
    with log.open("w") as out:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                "app/streamlit_app.py",
                "--server.headless",
                "true",
                "--server.port",
                str(port),
                "--browser.gatherUsageStats",
                "false",
            ],
            cwd=ROOT,
            stdout=out,
            stderr=subprocess.STDOUT,
        )
        url = f"http://127.0.0.1:{port}"
        try:
            deadline = time.time() + 60
            while time.time() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"Streamlit exited early, see {log}")
                try:
                    if urllib.request.urlopen(f"{url}/_stcore/health", timeout=2).status == 200:  # noqa: S310
                        break
                except OSError:
                    time.sleep(0.5)
            else:
                raise RuntimeError(f"Streamlit did not become healthy, see {log}")
            yield url
        finally:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()


def _chrome(width: int = 1400, height: int = 1000) -> webdriver.Chrome:
    opts = webdriver.ChromeOptions()
    for arg in (
        "--headless=new",
        "--no-sandbox",
        "--disable-gpu",
        "--disable-dev-shm-usage",
        f"--window-size={width},{height}",
    ):
        opts.add_argument(arg)
    if not os.environ.get("UI_BASE_URL"):
        opts.add_argument("--no-proxy-server")  # a corporate proxy must not intercept localhost
    opts.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    path = os.environ.get("CHROMEDRIVER")
    return webdriver.Chrome(service=Service(path) if path else Service(), options=opts)


@pytest.fixture
def driver(request):
    drv = _chrome()
    request.node.driver = drv
    yield drv
    drv.quit()


@pytest.fixture
def page(driver, base_url) -> DashboardPage:
    return DashboardPage(driver, base_url).open()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    drv = getattr(item, "driver", None)
    if report.when == "call" and report.failed and drv is not None:
        ARTIFACTS.mkdir(exist_ok=True)
        shot = ARTIFACTS / f"{item.name}.png"
        try:
            drv.save_screenshot(str(shot))
            report.sections.append(("screenshot", str(shot)))
        except Exception:  # the browser may already be gone; the original failure is what matters
            pass
