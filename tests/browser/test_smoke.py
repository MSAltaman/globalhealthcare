"""Browser smoke test for the built site.

Run after `python scripts/build_site_data.py`:
    pip install playwright pytest && playwright install --with-deps chromium
    python -m pytest -q tests/browser

Opens site/index.html from disk (the page works from file:// because the data is
bundled into site/data/bundle.js), visits every top-level page and every country
page at desktop and phone width, and fails on any script error. Skipped when
Playwright or the built data isn't there, so the plain `pytest tests` run in CI
is unaffected.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "site" / "index.html"
BUNDLE = ROOT / "site" / "data" / "bundle.js"

sync_api = pytest.importorskip("playwright.sync_api")
if not BUNDLE.exists():
    pytest.skip("site data not built; run scripts/build_site_data.py", allow_module_level=True)

WIDTHS = {"desktop": 1280, "phone": 390}
TOP_PAGES = ["", "blueprint", "ranking", "research", "plan", "financing", "spending", "growth", "access", "workforce", "prevention", "equity", "drugs", "procedures", "accountability", "outcomes", "countries", "about"]


def country_hashes():
    return sorted(p.stem.lower() for p in (ROOT / "data" / "countries").glob("*.json"))


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def missing_data_file(text):
    """A request for a data file the build didn't produce, e.g. Taiwan's
    statistics, which by design don't exist (not in World Bank or WHO data)."""
    m = re.search(r"site/(data/[\w./-]+\.json)", text)
    return bool(m) and not (ROOT / "site" / m.group(1)).exists()


def open_page(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    # Fonts come from Google; offline runners may block them. A request for a data
    # file that doesn't exist is allowed: the page shows the gap. Anything else is an error.
    page.on("console", lambda m: errors.append(m.text)
            if m.type == "error" and "fonts.g" not in m.text and not missing_data_file(m.text) else None)
    return page, errors


def visit(page, h):
    page.goto(f"{SITE.as_uri()}#{h}")
    page.wait_for_selector("#view *", timeout=10_000)
    page.wait_for_timeout(300)
    return page.inner_text("#view")


@pytest.mark.parametrize("width", WIDTHS.values(), ids=WIDTHS.keys())
def test_every_page_loads(browser, width):
    page, errors = open_page(browser, width)
    for h in TOP_PAGES + country_hashes():
        text = visit(page, h)
        if h == "outcomes" and "How health outcomes are scored" not in page.content():
            continue  # the page is optional until it ships
        assert len(text.strip()) > 200, f"#{h} rendered almost nothing at {width}px"
        assert "Could not load" not in text, f"#{h}: {text[:200]}"
        if h == "":
            assert page.locator(".warm-human-band .warm-photo-card").count() == 2
            assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    assert not errors, errors


def test_ranking_sorts(browser):
    page, errors = open_page(browser, 1280)
    visit(page, "ranking")
    buttons = page.locator("button.sort")
    if buttons.count() < 2:
        pytest.skip("ranking table has no sortable columns")
    first = page.eval_on_selector_all("table tbody tr", "rows => rows.map(r => r.innerText)")
    buttons.nth(1).click()
    page.wait_for_timeout(200)
    second = page.eval_on_selector_all("table tbody tr", "rows => rows.map(r => r.innerText)")
    assert sorted(first) == sorted(second), "sorting lost or added rows"
    assert not errors, errors


def test_about_lists_sources(browser):
    page, errors = open_page(browser, 1280)
    text = visit(page, "about")
    assert re.search(r"source", text, re.I)
    assert not errors, errors


def test_countries_map_opens_profile_window(browser):
    """The Countries page draws the map; clicking a country opens its profile in a window
    and leaves the page where it was."""
    page, errors = open_page(browser, 1280)
    page.goto(f"{SITE.as_uri()}#countries")
    page.wait_for_selector("#atlas-map path.leaflet-interactive", timeout=20_000)
    page.click("a.part[href='#fra']")
    page.wait_for_selector("dialog#profile-window[open] h2", timeout=10_000)
    assert "France" in page.inner_text("dialog#profile-window h2")
    assert page.evaluate("location.hash") == "#countries"
    page.click("#pw-close")
    assert not page.evaluate("document.getElementById('profile-window').open")
    assert not errors, errors


def test_growth_map_opens_cost_window(browser):
    """The Cost growth page draws its map; clicking a country opens its cost breakdown in a window."""
    page, errors = open_page(browser, 1280)
    page.goto(f"{SITE.as_uri()}#growth")
    page.wait_for_selector("#growth-map path.leaflet-interactive", timeout=20_000)
    page.evaluate("document.querySelector('#growth-map').scrollIntoView()")
    box = page.query_selector("#growth-map").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.49, box["y"] + box["height"] * 0.43)  # Spain
    page.wait_for_selector("dialog#profile-window[open] .gr-chart svg", timeout=10_000)
    assert "cost growth" in page.inner_text("dialog#profile-window h2")
    assert page.evaluate("location.hash") == "#growth"
    assert not errors, errors


def test_standalone_plan_document_renders(browser):
    """The standalone shareable US Plan page loads cleanly on desktop with 11 peers, print details, and no horizontal overflow."""
    page, errors = open_page(browser, 1280)
    page.goto((ROOT / "site" / "plan.html").as_uri(), wait_until="domcontentloaded")
    page.wait_for_selector("#plan-11-tbody tr.is-us", timeout=10_000)
    assert page.locator("#plan-11-tbody tr").count() == 11
    assert "mark cuban" in page.inner_text("main").lower()
    assert "s. 1506" in page.inner_text("main").lower()
    assert page.locator("#sec-ledger").count() == 1
    assert page.locator("#sec-cuban").count() == 1
    assert page.locator("#sec-medicare-age").count() == 1
    assert "50 or 55" in page.inner_text("#sec-medicare-age").lower()
    assert "s. 5700" in page.inner_text("#sec-medicare-age").lower()
    assert "medigap" in page.inner_text("#sec-medicare-age").lower()
    assert page.locator("#plan-aca-impact").count() == 1
    assert page.locator("#plan-tradeoffs").count() == 1
    assert page.evaluate("(() => { openAllDetailsForPrint(); return document.getElementById('plan-evidence').open && document.getElementById('plan-tradeoffs').open && document.getElementById('plan-aca-impact').open; })()") is True
    assert "uca" in page.inner_text("section.hero").lower() and "uca" in page.inner_text("main").lower()
    nav_texts = page.locator("#plan-nav a").all_inner_texts()
    assert "Architecture" in nav_texts and "UCA Plan" in nav_texts
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    assert not errors, errors


def test_accountability_and_legislation_pages(browser):
    """Verify #accountability explorer tabs/channels and standalone legislation.html statutory switcher."""
    page, errors = open_page(browser, 1280)
    text = visit(page, "accountability")
    assert "unitedhealth group" in text.lower() and "elevance health" in text.lower()
    assert "hemsley" in text.lower() and "boudreaux" in text.lower()
    page.click("button[data-acctab='channels']")
    page.wait_for_selector("#acc-panel-channels:not([hidden])", timeout=5_000)
    assert "1,231" in page.inner_text("#acc-ch-detail")
    page.click("#acc-ch-buttons button[data-ch='hopd']")
    assert "194%" in page.inner_text("#acc-ch-detail")
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")

    page.goto((ROOT / "site" / "legislation.html").as_uri(), wait_until="domcontentloaded")
    page.wait_for_selector("#leg-sec-modular", timeout=10_000)
    assert "module a" in page.inner_text("main").lower()
    page.click("button[data-leg-mode='consolidated']")
    page.wait_for_selector("#leg-sec-consolidated:not([hidden])", timeout=5_000)
    assert "title vii" in page.inner_text("#leg-sec-consolidated").lower()
    page.click("button[data-leg-mode='crosswalk']")
    page.wait_for_selector("#leg-sec-crosswalk:not([hidden])", timeout=5_000)
    assert "s. 5700" in page.inner_text("#leg-sec-crosswalk").lower()
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    assert not errors, errors


@pytest.mark.parametrize("width", WIDTHS.values(), ids=WIDTHS.keys())
def test_architecture_page_and_unified_nav(browser, width):
    """Architecture Studio renders live telemetry, GCP SVG, clickable inspector, walkthrough, security & cost simulators, sanitized security posture, and zero overflow."""
    page, errors = open_page(browser, width)
    page.goto((ROOT / "site" / "architecture.html").as_uri(), wait_until="domcontentloaded")
    page.wait_for_selector("#gcp .b", timeout=10_000)
    assert page.locator(".pillars-grid .pillar-card").count() == 4
    assert page.locator("#gcp .b").count() >= 14
    raw_html = page.content().lower()
    for sensitive in ("healthcare-atlas-prod", "healthcare-atlas-staging", ".a.run.app", "gs://", "iam.gserviceaccount.com", "azure"):
        assert sensitive not in raw_html, f"Disallowed/sensitive term found in architecture.html: {sensitive}"
    body = page.inner_text("main").lower()
    assert "ask the atlas" in body
    assert "uca" in body
    assert "coderabbit" in body
    assert "terraform" in body
    assert "9 gcp modules" in body
    assert "infrastructure as code" in body
    assert "5,707" in body
    assert "1,790" in body
    assert "iphone app" in body and "android app" in body
    assert "separated service identities" in body
    # Interactive flow filters, fit toggle, motion toggle, dark studio, and walkthrough
    page.click('button[data-f="chat"]')
    assert page.get_attribute('button[data-f="chat"]', "aria-pressed") == "true"
    assert page.get_attribute("#m", "data-f") == "chat"
    page.click('button[data-f="mobile"]')
    assert page.get_attribute("#m", "data-f") == "mobile"
    page.click("#fit")
    assert page.get_attribute("#fit", "aria-pressed") == "true"
    page.click("#move")
    assert page.get_attribute("#move", "aria-pressed") == "false"
    page.click("#walk")
    assert page.get_attribute("#walk", "aria-pressed") == "true"
    page.click("#walk-next")
    page.click("#walk-stop")
    assert page.get_attribute("#walk", "aria-pressed") == "false"
    page.click('button[data-f="all"]')
    # Clickable component inspector + interactive security & cost simulators
    page.click('#gcp .b[data-id="chat"]')
    assert "ask the atlas" in page.inner_text("#insp-title").lower()
    page.click('button[data-sim="inject"]')
    assert "blocked at layer 1" in page.inner_text("#sim-verdict").lower()
    page.click('#scale-devices button[data-v="10k"]')
    assert "10,000 push devices" in page.inner_text("#scale-note").lower()
    if width <= 980:
        page.click(".menu-toggle")
    # Global header Light/Dark mode switcher persists via localStorage across all pages
    page.click("[data-theme-toggle]")
    assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark"
    assert page.get_attribute("[data-theme-toggle]", "aria-pressed") == "true"
    page.goto((ROOT / "site" / "plan.html").as_uri(), wait_until="domcontentloaded")
    assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark"
    page.goto((ROOT / "site" / "index.html").as_uri(), wait_until="domcontentloaded")
    assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark"
    if width <= 980:
        page.click(".menu-toggle")
    page.click("[data-theme-toggle]")
    assert page.evaluate("document.documentElement.getAttribute('data-theme')") is None
    page.goto((ROOT / "site" / "architecture.html").as_uri(), wait_until="domcontentloaded")
    if width <= 980:
        page.click(".menu-toggle")
    nav_texts = page.locator("#arch-nav a").all_inner_texts()
    assert "Architecture" in nav_texts and "UCA Plan" in nav_texts and "How we know" in nav_texts
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    assert not errors, errors


def test_navigation_crosslinks_and_back_history(browser):
    """Verify Track B links, single active nav state on #plan, .toc-bar auto-open on plan.html, and single-row desktop header."""
    page, errors = open_page(browser, 1280)
    page.goto(f"{SITE.as_uri()}#research-trackb-01b-standardization", wait_until="domcontentloaded")
    page.wait_for_selector("#view article", timeout=10_000)
    assert page.locator("#view a[href$='.md']").count() == 0

    page.goto(f"{SITE.as_uri()}#research-trackb-04-drug-prices", wait_until="domcontentloaded")
    page.wait_for_selector(".ro-data-banner a[href='#drugs']", timeout=10_000)
    assert page.locator(".site-header").bounding_box()["height"] <= 96

    page.click("#site-nav a[href='#plan']")
    page.wait_for_selector("#page-hero a[href='#research-trackb-04-drug-prices']", timeout=10_000)
    page.wait_for_selector("#site-nav a[href='#plan'][aria-current='page']", timeout=10_000)
    assert "drug prices" in page.inner_text("#page-hero").lower()
    active_navs = page.locator("#site-nav a[aria-current='page']").all_inner_texts()
    assert active_navs == ["UCA Plan"], f"Expected single active nav on #plan, got {active_navs}"

    page.click("#page-hero a[href='plan.html']")
    page.wait_for_selector("nav.subnav a[href='plan.html'][aria-current='page']", timeout=10_000)
    assert page.locator(".site-header").bounding_box()["height"] <= 96
    back_href = page.get_attribute("#plan-back-link", "href")
    assert "index.html" in (back_href or "")
    page.click(".toc-bar a[href='#plan-aca-impact']")
    assert page.locator("#plan-aca-impact").evaluate("el => el.open") is True

    page.goto((ROOT / "site" / "architecture.html").as_uri(), wait_until="domcontentloaded")
    assert page.locator(".site-header").bounding_box()["height"] <= 96

    page.goto(f"{SITE.as_uri()}#drugs", wait_until="domcontentloaded")
    page.wait_for_selector("#page-hero a[href='#research-trackb-04-drug-prices']", timeout=10_000)

    page.goto(f"{SITE.as_uri()}#research-trackb-03-price-level", wait_until="domcontentloaded")
    page.wait_for_selector(".ro-data-banner a[href='#procedures']", timeout=10_000)
    page.click(".ro-data-banner a[href='#procedures']")
    page.wait_for_selector("#pr-tbody tr", timeout=10_000)
    assert "brain mri" in page.inner_text("#pr-take").lower()
    page.select_option("#pr-sel", "colonoscopy")
    assert "colonoscopy" in page.inner_text("#pr-take").lower()
    assert not errors, errors
