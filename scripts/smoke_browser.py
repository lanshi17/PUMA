"""Browser verification against running real services; no real model requests are made.

uv run --project pipeline --with playwright python scripts/smoke_browser.py
"""
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"


def main():
    ARTIFACTS.mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, executable_path="/usr/bin/google-chrome")
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto("http://127.0.0.1:5173", wait_until="networkidle")
        expect(page.get_by_role("heading", name="图像问答", exact=True)).to_be_visible()
        page.screenshot(path=str(ARTIFACTS / "puma-desktop.png"), full_page=True)
        expect(page.get_by_label("你想了解这张图像的什么信息？")).to_be_visible()
        files = list((ROOT / "data/raw/hc18").rglob("*_HC.png"))
        if files:
            page.get_by_label("选择超声图像", exact=True).set_input_files(str(files[0]))
            expect(page.locator(".ultrasound-preview")).to_be_visible()
            page.get_by_label("你想了解这张图像的什么信息？").fill("这张图像显示了什么结构？")
            page.screenshot(path=str(ARTIFACTS / "puma-image.png"), full_page=True)
        page.get_by_role("button", name="打开服务配置说明", exact=True).click()
        expect(page.get_by_role("dialog")).to_be_visible()
        expect(page.get_by_text("PUMA_API_BASE_URL", exact=True)).to_be_visible()
        page.get_by_role("button", name="关闭配置说明", exact=True).click()
        page.get_by_role("button", name="数据工作台", exact=False).first.click()
        page.wait_for_load_state("networkidle")
        expect(page.get_by_role("heading", name="数据工作台", exact=True)).to_be_visible()
        expect(page.get_by_text("HC18 fetal head circumference", exact=True)).to_be_visible(timeout=30000)
        page.screenshot(path=str(ARTIFACTS / "puma-datasets.png"), full_page=True)
        page.get_by_role("button", name="实验对比", exact=False).first.click()
        page.wait_for_load_state("networkidle")
        expect(page.get_by_role("heading", name="实验对比", exact=True)).to_be_visible()
        page.screenshot(path=str(ARTIFACTS / "puma-experiments.png"), full_page=True)
        page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_role("button", name="图像问答", exact=False).first.click()
        page.wait_for_load_state("networkidle")
        overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
        assert not overflow, "Horizontal overflow on mobile"
        page.screenshot(path=str(ARTIFACTS / "puma-mobile.png"), full_page=True)
        assert not errors, errors
        print(json.dumps({"status": "passed", "page_errors": errors, "mobile_overflow": overflow,
                          "uploaded_real_dataset_image": bool(files), "model_requests": 0,
                          "screenshots": "artifacts/puma-*.png"}, ensure_ascii=False))
        browser.close()


if __name__ == "__main__":
    main()
