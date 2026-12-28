# -*- coding: utf-8 -*-
import re
from datetime import datetime

from pathlib import Path
try:
    from patchright.async_api import Playwright, async_playwright
except ImportError:
    from playwright.async_api import Playwright, async_playwright
import os
import asyncio

from conf import LOCAL_CHROME_PATH, LOCAL_CHROME_HEADLESS
from uploader.tk_uploader.tk_config import Tk_Locator
from utils.base_social_media import set_init_script
from utils.files_times import get_absolute_path
from utils.log import tiktok_logger

TIKTOK_PROXY = os.environ.get("SAU_TIKTOK_PROXY", "").strip()


def _proxy_options(proxy: str | None) -> dict[str, str] | None:
    address = (os.environ.get("SAU_TIKTOK_PROXY", "") if proxy is None else proxy) or ""
    address = address.strip()
    return {"server": address} if address else None


def _build_launch_kwargs(
    headless: bool,
    proxy: str | None = None,
    executable_path: str | None = None,
    extra_args: list[str] | None = None,
) -> dict:
    kwargs: dict = {"headless": headless}
    resolved_exec = LOCAL_CHROME_PATH if executable_path is None else executable_path
    if resolved_exec:
        kwargs["executable_path"] = resolved_exec
    else:
        kwargs["channel"] = "chromium"
    args = ["--no-sandbox", "--disable-blink-features=AutomationControlled"]
    if extra_args:
        args.extend(extra_args)
    kwargs["args"] = args
    proxy_cfg = _proxy_options(proxy)
    if proxy_cfg is not None:
        kwargs["proxy"] = proxy_cfg
    return kwargs


def _resolve_account_file(account_file: str | Path) -> str:
    path = Path(account_file).expanduser()
    if path.is_absolute() or len(path.parts) > 1:
        return str(path.resolve())
    return get_absolute_path(str(account_file), "tk_uploader")


async def cookie_auth(account_file, proxy: str | None = None):
    account_file = _resolve_account_file(account_file)
    if not os.path.exists(account_file):
        return False
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            **_build_launch_kwargs(headless=LOCAL_CHROME_HEADLESS, proxy=proxy)
        )
        try:
            context = await browser.new_context(storage_state=account_file)
            context = await set_init_script(context)
            # 创建一个新的页面
            page = await context.new_page()
            # 访问指定的 URL
            await page.goto(
                "https://www.tiktok.com/tiktokstudio/upload?lang=en",
                timeout=120000,
                wait_until="domcontentloaded",
            )
            upload_ready_selector = (
                'iframe[data-tt="Upload_index_iframe"], '
                'div.upload-container, '
                'input[type="file"], '
                'button:has-text("Select video")'
            )
            for _ in range(20):
                if "/login" in page.url.lower():
                    tiktok_logger.error("[+] cookie expired")
                    return False
                if await page.locator(upload_ready_selector).count() > 0:
                    break
                await page.wait_for_timeout(1000)
            if "/login" in page.url.lower():
                tiktok_logger.error("[+] cookie expired")
                return False
            try:
                # 选择所有的 select 元素
                select_elements = await page.query_selector_all('select')
                for element in select_elements:
                    class_name = await element.get_attribute('class')
                    # 使用正则表达式匹配特定模式的 class 名称
                    if class_name and re.match(r'tiktok-.*-SelectFormContainer.*', class_name):
                        tiktok_logger.error("[+] cookie expired")
                        return False
                tiktok_logger.success("[+] cookie valid")
                return True
            except Exception:
                tiktok_logger.success("[+] cookie valid")
                return True
        finally:
            await browser.close()


async def tiktok_setup(
    account_file,
    handle=False,
    return_detail: bool = False,
    headless: bool = False,
    proxy: str | None = None,
):
    account_file = _resolve_account_file(account_file)
    if not os.path.exists(account_file) or not await cookie_auth(account_file, proxy=proxy):
        if not handle:
            result = {
                "success": False,
                "status": "cookie_invalid",
                "message": "TikTok cookie文件不存在或已失效",
                "account_file": str(account_file),
            }
            return result if return_detail else False
        tiktok_logger.info('[+] cookie file is not existed or expired. Now open the browser auto. Please login with your way(gmail phone, whatever, the cookie file will generated after login')
        await get_tiktok_cookie(account_file, headless=headless, proxy=proxy)
        ok = os.path.exists(account_file)
        result = {
            "success": ok,
            "status": "logged_in" if ok else "failed",
            "message": "TikTok 登录态已保存" if ok else "TikTok 登录态保存失败",
            "account_file": str(account_file),
        }
        return result if return_detail else ok
    result = {
        "success": True,
        "status": "cookie_valid",
        "message": "TikTok cookie有效",
        "account_file": str(account_file),
    }
    return result if return_detail else True


async def get_tiktok_cookie(account_file, headless: bool = False, proxy: str | None = None):
    account_file = _resolve_account_file(account_file)
    Path(account_file).parent.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as playwright:
        launch_kwargs = _build_launch_kwargs(
            headless=headless,
            proxy=proxy,
            extra_args=['--lang=en-GB'],
        )
        # Make sure to run headed.
        browser = await playwright.chromium.launch(**launch_kwargs)
        try:
            # Setup context however you like.
            context = await browser.new_context()  # Pass any options
            context = await set_init_script(context)
            # Pause the page, and start recording manually.
            page = await context.new_page()
            await page.goto(
                "https://www.tiktok.com/login?lang=en",
                timeout=120000,
                wait_until="domcontentloaded",
            )
            await page.pause()
            # 点击调试器的继续，保存cookie
            await context.storage_state(path=account_file)
        finally:
            await browser.close()


class TiktokVideo(object):
    def __init__(
        self,
        title,
        file_path,
        tags,
        publish_date,
        account_file,
        thumbnail_path=None,
        headless: bool = LOCAL_CHROME_HEADLESS,
        proxy: str | None = None,
    ):
        self.title = title
        self.file_path = file_path
        self.tags = tags
        self.publish_date = publish_date
        self.thumbnail_path = thumbnail_path
        self.account_file = _resolve_account_file(account_file)
        self.local_executable_path = LOCAL_CHROME_PATH
        self.headless = headless
        self.proxy = proxy
        self.locator_base = None

    async def set_schedule_time(self, page, publish_date):
        schedule_input_element = self.locator_base.get_by_label('Schedule')
        await schedule_input_element.wait_for(state='visible')  # 确保按钮可见

        await schedule_input_element.click(force=True)
        if await self.locator_base.locator('div.TUXButton-content >> text=Allow').count():
            await self.locator_base.locator('div.TUXButton-content >> text=Allow').click()

        scheduled_picker = self.locator_base.locator('div.scheduled-picker')
        await scheduled_picker.locator('div.TUXInputBox').nth(1).click()

        calendar_month = await self.locator_base.locator(
            'div.calendar-wrapper span.month-title').inner_text()

        n_calendar_month = datetime.strptime(calendar_month, '%B').month

        schedule_month = publish_date.month

        if n_calendar_month != schedule_month:
            if n_calendar_month < schedule_month:
                arrow = self.locator_base.locator('div.calendar-wrapper span.arrow').nth(-1)
            else:
                arrow = self.locator_base.locator('div.calendar-wrapper span.arrow').nth(0)
            await arrow.click()

        # day set
        valid_days_locator = self.locator_base.locator(
            'div.calendar-wrapper span.day.valid')
        valid_days = await valid_days_locator.count()
        for i in range(valid_days):
            day_element = valid_days_locator.nth(i)
            text = await day_element.inner_text()
            if text.strip() == str(publish_date.day):
                await day_element.click()
                break
        # time set
        await scheduled_picker.locator('div.TUXInputBox').nth(0).click()

        hour_str = publish_date.strftime("%H")
        correct_minute = int(publish_date.minute / 5)
        minute_str = f"{correct_minute:02d}"

        hour_selector = f"span.tiktok-timepicker-left:has-text('{hour_str}')"
        minute_selector = f"span.tiktok-timepicker-right:has-text('{minute_str}')"

        # pick hour first
        await page.wait_for_timeout(1000)  # 等待500毫秒
        await self.locator_base.locator(hour_selector).click()
        # click time button again
        await page.wait_for_timeout(1000)  # 等待500毫秒
        # pick minutes after
        await self.locator_base.locator(minute_selector).click()

        # click title to remove the focus.
        # await self.locator_base.locator("h1:has-text('Upload video')").click()

    async def handle_upload_error(self, page):
        tiktok_logger.info("video upload error retrying.")
        select_file_button = self.locator_base.locator('button[aria-label="Select file"]')
        async with page.expect_file_chooser() as fc_info:
            await select_file_button.click()
        file_chooser = await fc_info.value
        await file_chooser.set_files(self.file_path)

    async def upload(self, playwright: Playwright) -> None:
        browser = await playwright.chromium.launch(
            **_build_launch_kwargs(
                headless=self.headless,
                proxy=self.proxy,
                executable_path=self.local_executable_path,
            )
        )
        context = await browser.new_context(storage_state=f"{self.account_file}")
        # context = await set_init_script(context)
        page = await context.new_page()

        # change language to eng first
        await self.change_language(page)
        await page.goto(
            "https://www.tiktok.com/tiktokstudio/upload",
            timeout=120000,
            wait_until="domcontentloaded",
        )
        tiktok_logger.info(f'[+]Uploading-------{self.title}.mp4')

        await page.wait_for_url("**/tiktokstudio/upload**", timeout=30000)

        try:
            await page.wait_for_selector(
                'iframe[data-tt="Upload_index_iframe"], div.upload-container, button:has-text("Select video")',
                timeout=20000,
            )
            tiktok_logger.info("Upload container appeared.")
        except Exception:
            tiktok_logger.warning("Upload container selector not matched within timeout, continuing.")

        await self.choose_base_locator(page)
        await self.dismiss_modals(page)

        upload_button = self.locator_base.locator(
            'button:has-text("Select video"):visible')
        await upload_button.wait_for(state='visible')  # 确保按钮可见

        async with page.expect_file_chooser() as fc_info:
            await upload_button.click()
        file_chooser = await fc_info.value
        await file_chooser.set_files(self.file_path)

        await page.wait_for_timeout(1500)
        await self.dismiss_modals(page)
        await self.add_title_tags(page)
        # detect upload status
        await self.detect_upload_status(page)
        if self.thumbnail_path:
            tiktok_logger.info(f'[+] Uploading thumbnail file {self.title}.png')
            await self.upload_thumbnails(page)

        if self.publish_date != 0:
            await self.set_schedule_time(page, self.publish_date)

        await self.click_publish(page)
        try:
            video_id = await self.get_last_video_id(page)
            tiktok_logger.success(f"video_id: {video_id}")
        except Exception as exc:
            tiktok_logger.warning(f"  [-] Published but could not read last video_id: {exc}")

        await context.storage_state(path=f"{self.account_file}")  # save cookie
        tiktok_logger.info('  [-] update cookie！')
        await asyncio.sleep(2)  # close delay for look the video status
        # close all
        await context.close()
        await browser.close()

    async def dismiss_modals(self, page, *, prefer_confirm: bool = False) -> bool:
        """Dismiss TikTok Studio floating modals (e.g. automatic content check prompt)."""
        dismissed_any = False
        if prefer_confirm:
            button_texts = (
                "post now",
                "continue to post",
                "continue",
                "confirm",
                "post",
                "allow",
                "got it",
                "ok",
            )
        else:
            button_texts = (
                "skip",
                "cancel",
                "not now",
                "no thanks",
                "got it",
                "dismiss",
                "close",
                "done",
                "finish",
                "ok",
                "allow",
                "turn on",
                "next",
            )

        inspect_modal_js = """
        () => {
            const overlays = Array.from(document.querySelectorAll(
                '.TUXModal-overlay[data-transition-status="open"], ' +
                '.TUXModal-overlay, ' +
                '[data-floating-ui-portal] [role="dialog"], ' +
                'div.common-modal-confirm-modal, ' +
                '.react-joyride__overlay, ' +
                '#react-joyride-portal [role="alertdialog"], ' +
                '.react-joyride__tooltip'
            )).filter((el) => {
                const style = window.getComputedStyle(el);
                if (style.display === 'none' || style.visibility === 'hidden' || parseFloat(style.opacity || '1') === 0) {
                    return false;
                }
                const r = el.getBoundingClientRect();
                return r.width > 0 && r.height > 0;
            });
            if (!overlays.length) return null;

            const targetOverlay = overlays[overlays.length - 1];
            const root =
                targetOverlay.closest('[data-floating-ui-portal], #react-joyride-portal') ||
                targetOverlay.parentElement ||
                targetOverlay;

            const candidates = Array.from(root.querySelectorAll(
                'button, [role="button"], .TUXButton, .TUXButton-content, a'
            )).filter((el) => {
                const style = window.getComputedStyle(el);
                if (style.display === 'none' || style.visibility === 'hidden') return false;
                const r = el.getBoundingClientRect();
                return r.width > 0 && r.height > 0;
            });

            const buttons = [];
            for (const el of candidates) {
                const parentBtn = el.parentElement && el.parentElement.closest('button, [role="button"], .TUXButton');
                if (parentBtn && root.contains(parentBtn) && candidates.includes(parentBtn)) continue;
                const r = el.getBoundingClientRect();
                const label = (el.innerText || el.textContent || el.getAttribute('aria-label') || '')
                    .replace(/\\s+/g, ' ')
                    .trim();
                buttons.push({
                    label,
                    aria: (el.getAttribute('aria-label') || '').trim(),
                    action: (el.getAttribute('data-action') || '').trim(),
                    x: r.left + r.width / 2,
                    y: r.top + r.height / 2,
                });
            }

            const textSnippet = (root.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 200);
            return { textSnippet, buttons };
        }
        """

        for _ in range(10):
            try:
                modal_info = await page.evaluate(inspect_modal_js)
            except Exception:
                break

            if not modal_info:
                break

            buttons = modal_info.get("buttons") or []
            text_snippet = modal_info.get("textSnippet") or ""
            tiktok_logger.info(
                f"  [-] Detected TikTok modal: {text_snippet!r} | buttons={[b['label'] for b in buttons]}"
            )

            chosen = None
            # 0) React Joyride skip/close buttons when not confirming publish
            if not prefer_confirm:
                for action_name in ("skip", "close"):
                    for btn in buttons:
                        if btn.get("action", "").lower() == action_name:
                            chosen = btn
                            break
                    if chosen:
                        break

            # 1) Exact case-insensitive label match
            if not chosen:
                for target in button_texts:
                    for btn in buttons:
                        if btn["label"].lower() == target:
                            chosen = btn
                            break
                    if chosen:
                        break

            # 2) Substring label match
            if not chosen:
                for target in button_texts:
                    for btn in buttons:
                        if target in btn["label"].lower():
                            chosen = btn
                            break
                    if chosen:
                        break

            # 3) Close icon aria-label match
            if not chosen:
                for btn in buttons:
                    if "close" in btn["aria"].lower():
                        chosen = btn
                        break

            # 4) Fallback to first visible button in modal
            if not chosen and buttons:
                chosen = buttons[0]

            if chosen:
                tiktok_logger.info(
                    f"  [-] Dismissing TikTok modal via '{chosen['label'] or chosen['aria'] or chosen.get('action')}' "
                    f"at ({chosen['x']:.0f}, {chosen['y']:.0f})"
                )
                await page.mouse.click(chosen["x"], chosen["y"])
                dismissed_any = True
                await page.wait_for_timeout(800)
                continue

            tiktok_logger.info("  [-] Dismissing TikTok modal via Escape")
            try:
                await page.keyboard.press("Escape")
            except Exception:
                break
            dismissed_any = True
            await page.wait_for_timeout(800)

        return dismissed_any

    async def add_title_tags(self, page):
        editor_locator = self.locator_base.locator('div.public-DraftEditor-content')
        await editor_locator.wait_for(state="visible", timeout=30000)
        for attempt in range(3):
            await self.dismiss_modals(page)
            try:
                await editor_locator.click(timeout=10000)
                break
            except Exception:
                if attempt == 2:
                    raise
                await page.wait_for_timeout(1000)

        await page.keyboard.press("End")

        await page.keyboard.press("Control+A")

        await page.keyboard.press("Delete")

        await page.keyboard.press("End")

        await page.wait_for_timeout(1000)  # 等待1秒

        await page.keyboard.insert_text(self.title)
        await page.wait_for_timeout(1000)  # 等待1秒
        await page.keyboard.press("End")

        await page.keyboard.press("Enter")

        # tag part
        for index, tag in enumerate(self.tags, start=1):
            tiktok_logger.info("Setting the %s tag" % index)
            await page.keyboard.press("End")
            await page.wait_for_timeout(1000)  # 等待1秒
            await page.keyboard.insert_text("#" + tag + " ")
            await page.keyboard.press("Space")
            await page.wait_for_timeout(1000)  # 等待1秒

            await page.keyboard.press("Backspace")
            await page.keyboard.press("End")

    async def upload_thumbnails(self, page):
        await self.locator_base.locator(".cover-container").click()
        await self.locator_base.locator(".cover-edit-container >> text=Upload cover").click()
        async with page.expect_file_chooser() as fc_info:
            await self.locator_base.locator(".upload-image-upload-area").click()
            file_chooser = await fc_info.value
            await file_chooser.set_files(self.thumbnail_path)
        await self.locator_base.locator('div.cover-edit-panel:not(.hide-panel)').get_by_role(
            "button", name="Confirm").click()
        await page.wait_for_timeout(3000)  # wait 3s, fix it later

    async def change_language(self, page):
        # set the language to english
        await page.goto("https://www.tiktok.com", timeout=120000, wait_until="domcontentloaded")
        await page.wait_for_selector('[data-e2e="nav-more-menu"]')
        # 已经设置为英文, 省略这个步骤
        if await page.locator('[data-e2e="nav-more-menu"]').text_content() == "More":
            return

        await page.locator('[data-e2e="nav-more-menu"]').click()
        await page.locator('[data-e2e="language-select"]').click()
        await page.locator('#creator-tools-selection-menu-header >> text=English (US)').click()

    async def _get_post_button(self):
        for selector in (
            'button[data-e2e="post_video_button"]',
            'div.button-group button:has-text("Post")',
            'button:has-text("Post")',
            'div.button-group button',
        ):
            locator = self.locator_base.locator(selector).first
            if await locator.count():
                return locator
        return self.locator_base.locator('div.button-group button').nth(0)

    async def click_publish(self, page):
        for _ in range(60):
            try:
                await self.dismiss_modals(page, prefer_confirm=True)
                publish_button = await self._get_post_button()
                if await publish_button.count() and await publish_button.is_visible():
                    await publish_button.click(timeout=5000)

                await page.wait_for_timeout(1000)
                await self.dismiss_modals(page, prefer_confirm=True)

                await page.wait_for_url("**/tiktokstudio/content**", timeout=3000)
                tiktok_logger.success("  [-] video published success")
                return
            except Exception as e:
                if "/tiktokstudio/content" in page.url:
                    tiktok_logger.success("  [-] video published success")
                    return
                tiktok_logger.info(f"  [-] video publishing ({e})")
                await asyncio.sleep(1)
        raise RuntimeError("TikTok publish timed out waiting for redirect to tiktokstudio/content")

    async def get_last_video_id(self, page):
        await page.wait_for_selector('div[data-tt="components_PostTable_Container"]', timeout=15000)
        video_list_locator = self.locator_base.locator('div[data-tt="components_PostTable_Container"] div[data-tt="components_PostInfoCell_Container"] a')
        if await video_list_locator.count():
            first_video_obj = await video_list_locator.nth(0).get_attribute('href')
            video_id = re.search(r'video/(\d+)', first_video_obj).group(1) if first_video_obj else None
            return video_id


    async def detect_upload_status(self, page):
        while True:
            try:
                await self.dismiss_modals(page)
                post_btn = await self._get_post_button()
                disabled = await post_btn.get_attribute("disabled")
                aria_disabled = await post_btn.get_attribute("aria-disabled")
                data_loading = await post_btn.get_attribute("data-loading")
                if disabled is None and aria_disabled != "true" and data_loading != "true":
                    tiktok_logger.info("  [-]video uploaded.")
                    break
                else:
                    tiktok_logger.info("  [-] video uploading...")
                    await asyncio.sleep(2)
                    if await self.locator_base.locator(
                            'button[aria-label="Select file"]').count():
                        tiktok_logger.info("  [-] found some error while uploading now retry...")
                        await self.handle_upload_error(page)
            except Exception:
                tiktok_logger.info("  [-] video uploading...")
                await asyncio.sleep(2)

    async def choose_base_locator(self, page):
        # await page.wait_for_selector('div.upload-container')
        if await page.locator('iframe[data-tt="Upload_index_iframe"]').count():
            self.locator_base = page.frame_locator(Tk_Locator.tk_iframe)
        else:
            self.locator_base = page.locator(Tk_Locator.default) 

    async def main(self):
        async with async_playwright() as playwright:
            await self.upload(playwright)
