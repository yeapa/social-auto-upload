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
            await page.wait_for_selector('iframe[data-tt="Upload_index_iframe"], div.upload-container', timeout=10000)
            tiktok_logger.info("Either iframe or div appeared.")
        except Exception as e:
            tiktok_logger.error("Neither iframe nor div appeared within the timeout.")

        await self.choose_base_locator(page)

        upload_button = self.locator_base.locator(
            'button:has-text("Select video"):visible')
        await upload_button.wait_for(state='visible')  # 确保按钮可见

        async with page.expect_file_chooser() as fc_info:
            await upload_button.click()
        file_chooser = await fc_info.value
        await file_chooser.set_files(self.file_path)

        await self.add_title_tags(page)
        # detect upload status
        await self.detect_upload_status(page)
        if self.thumbnail_path:
            tiktok_logger.info(f'[+] Uploading thumbnail file {self.title}.png')
            await self.upload_thumbnails(page)

        if self.publish_date != 0:
            await self.set_schedule_time(page, self.publish_date)

        await self.click_publish(page)
        tiktok_logger.success(f"video_id: {await self.get_last_video_id(page)}")

        await context.storage_state(path=f"{self.account_file}")  # save cookie
        tiktok_logger.info('  [-] update cookie！')
        await asyncio.sleep(2)  # close delay for look the video status
        # close all
        await context.close()
        await browser.close()

    async def add_title_tags(self, page):

        editor_locator = self.locator_base.locator('div.public-DraftEditor-content')
        await editor_locator.click()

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

    async def click_publish(self, page):
        success_flag_div = 'div.common-modal-confirm-modal'
        while True:
            try:
                publish_button = self.locator_base.locator('div.button-group button').nth(0)
                if await publish_button.count():
                    await publish_button.click()

                await page.wait_for_url("https://www.tiktok.com/tiktokstudio/content",  timeout=3000)
                tiktok_logger.success("  [-] video published success")
                break
            except Exception as e:
                tiktok_logger.exception(f"  [-] Exception: {e}")
                tiktok_logger.info("  [-] video publishing")
                await asyncio.sleep(0.5)

    async def get_last_video_id(self, page):
        await page.wait_for_selector('div[data-tt="components_PostTable_Container"]')
        video_list_locator = self.locator_base.locator('div[data-tt="components_PostTable_Container"] div[data-tt="components_PostInfoCell_Container"] a')
        if await video_list_locator.count():
            first_video_obj = await video_list_locator.nth(0).get_attribute('href')
            video_id = re.search(r'video/(\d+)', first_video_obj).group(1) if first_video_obj else None
            return video_id


    async def detect_upload_status(self, page):
        while True:
            try:
                # if await self.locator_base.locator('div.btn-post > button').get_attribute("disabled") is None:
                if await self.locator_base.locator(
                        'div.button-group > button >> text=Post').get_attribute("disabled") is None:
                    tiktok_logger.info("  [-]video uploaded.")
                    break
                else:
                    tiktok_logger.info("  [-] video uploading...")
                    await asyncio.sleep(2)
                    if await self.locator_base.locator(
                            'button[aria-label="Select file"]').count():
                        tiktok_logger.info("  [-] found some error while uploading now retry...")
                        await self.handle_upload_error(page)
            except:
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
