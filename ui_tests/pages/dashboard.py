"""Page object for the Streamlit dashboard: every selector and wait lives here, so tests read like user stories."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import TypeVar

from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
from selenium.webdriver import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support.ui import WebDriverWait

T = TypeVar("T")
TIMEOUT = 30


class DashboardPage:
    def __init__(self, driver: WebDriver, base_url: str):
        self.driver, self.base_url = driver, base_url

    # -- waiting ---------------------------------------------------------------------------------------------
    def wait(self, condition: Callable[[WebDriver], T], message: str = "", timeout: float = TIMEOUT) -> T:
        """Polls until the condition returns something truthy; ignores elements that Streamlit re-rendered meanwhile."""
        try:
            return WebDriverWait(self.driver, timeout, ignored_exceptions=(StaleElementReferenceException,)).until(
                condition, message
            )
        except TimeoutException as exc:
            raise AssertionError(f"timed out after {timeout}s: {message}") from exc

    def _visible(self, css: str) -> list[WebElement]:
        return [e for e in self.driver.find_elements(By.CSS_SELECTOR, css) if e.is_displayed()]

    # -- page ------------------------------------------------------------------------------------------------
    def open(self) -> DashboardPage:
        self.driver.get(self.base_url)
        self.wait(lambda d: d.find_elements(By.CSS_SELECTOR, "h1"), "the page heading never appeared")
        return self

    @property
    def heading(self) -> str:
        return self.driver.find_element(By.CSS_SELECTOR, "h1").text

    @property
    def window_title(self) -> str:
        return self.driver.title

    def captions(self) -> list[str]:
        return [e.text for e in self._visible('[data-testid="stCaptionContainer"]')]

    def has_exception(self) -> bool:
        return bool(self.driver.find_elements(By.CSS_SELECTOR, '[data-testid="stException"]'))

    def page_text(self) -> str:
        return self.driver.find_element(By.TAG_NAME, "body").text

    def horizontal_overflow(self) -> int:
        return self.driver.execute_script(
            "return document.documentElement.scrollWidth - document.documentElement.clientWidth;"
        )

    # -- KPI cards -------------------------------------------------------------------------------------------
    def kpis(self) -> dict[str, str]:
        cards = self.wait(lambda d: d.find_elements(By.CSS_SELECTOR, '[data-testid="stMetric"]'), "no KPI cards")
        out = {}
        for card in cards:
            label = card.find_element(By.CSS_SELECTOR, '[data-testid="stMetricLabel"]').text
            out[label] = card.find_element(By.CSS_SELECTOR, '[data-testid="stMetricValue"]').text
        return out

    # -- tabs ------------------------------------------------------------------------------------------------
    def tab_names(self) -> list[str]:
        return [t.text for t in self.driver.find_elements(By.CSS_SELECTOR, '[role="tab"]')]

    def open_tab(self, name: str) -> DashboardPage:
        tab = next(t for t in self.driver.find_elements(By.CSS_SELECTOR, '[role="tab"]') if t.text == name)
        tab.click()
        self.wait(lambda d: tab.get_attribute("aria-selected") == "true", f"tab '{name}' did not become selected")
        return self

    def charts(self) -> int:
        return len(self._visible(".vega-embed"))

    def tables(self) -> int:
        return len(self._visible('[data-testid="stDataFrame"]'))

    # -- widgets (Streamlit 1.5x renders sliders as a hidden range input) ---------------------------------------
    def _slider(self, label: str) -> WebElement:
        for s in self._visible('[data-testid="stSlider"]'):
            if label in s.text or label in (s.get_attribute("outerHTML") or ""):
                return s
        raise AssertionError(f"no visible slider labelled '{label}'")

    def slider_value(self, label: str) -> int:
        slider = self._slider(label)
        return int(slider.find_element(By.CSS_SELECTOR, '[data-testid="stSliderThumbValue"]').text)

    def set_slider(self, label: str, target: int) -> None:
        slider = self._slider(label)
        rng = slider.find_element(By.CSS_SELECTOR, 'input[type="range"]')
        step, lo, hi = (int(rng.get_attribute(a)) for a in ("step", "min", "max"))
        assert lo <= target <= hi and (target - lo) % step == 0, f"{target} is not a valid slider position"
        current = self.slider_value(label)
        self.driver.execute_script("arguments[0].focus()", rng)
        key = Keys.ARROW_RIGHT if target > current else Keys.ARROW_LEFT
        chain = ActionChains(self.driver)
        for _ in range(abs(target - current) // step):
            chain.send_keys(key)
        chain.perform()
        self.wait(lambda d: self.slider_value(label) == target, f"slider '{label}' never reached {target}")

    def choose(self, label: str, option: str) -> None:
        box = next(m for m in self._visible('[data-testid="stMultiSelect"]') if label in m.get_attribute("outerHTML"))
        field = box.find_element(By.CSS_SELECTOR, "input")
        field.click()
        field.send_keys(option)
        self.wait(lambda d: self._visible('[role="option"]'), f"no option '{option}' offered")
        field.send_keys(Keys.ENTER)

    # -- sellers tab -----------------------------------------------------------------------------------------
    def sellers_shown(self, expected: int | None = None) -> int:
        """Reads the 'N sellers shown' caption; with `expected` it waits for that value to appear."""

        def read(_: WebDriver) -> int | None:
            for text in self.captions():
                m = re.match(r"([\d,]+) sellers shown", text)
                if m:
                    value = int(m.group(1).replace(",", ""))
                    if expected is None or value == expected:
                        return value
            return None

        found = self.wait(
            read, f"the seller count never showed {expected}" if expected is not None else "no seller count"
        )
        return found
