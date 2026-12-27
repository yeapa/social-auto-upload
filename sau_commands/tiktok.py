"""tiktok 的命令参数与执行逻辑。"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sau_commands.arguments import (
    SCHEDULE_FORMAT,
    add_runtime_flags,
    existing_file_path,
    parse_tags,
    resolve_account_file,
    schedule_value,
)
from uploader.tk_uploader.main_chrome import (
    TiktokVideo,
    cookie_auth as tiktok_cookie_auth,
    tiktok_setup,
)


def register(platform_parsers):
    """声明本平台命令、参数及合法选项。"""
    schedule_help = SCHEDULE_FORMAT.replace("%", "%%")
    tiktok_parser = platform_parsers.add_parser("tiktok", help="TikTok operations")
    tiktok_actions = tiktok_parser.add_subparsers(dest="action", required=True)

    for action_name in ("login", "check"):
        action_parser = tiktok_actions.add_parser(action_name, help=f"TikTok {action_name}")
        action_parser.add_argument("--account", required=True, help="TikTok user-defined account_name")
        action_parser.add_argument(
            "--proxy",
            default=None,
            help="Optional HTTP/HTTPS/SOCKS5 proxy URL (supports http://user:pass@host:port); empty string forces direct",
        )
        if action_name == "login":
            add_runtime_flags(action_parser)
            action_parser.set_defaults(headless=False)

    upload_video_parser = tiktok_actions.add_parser("upload-video", help="Upload one video to TikTok")
    upload_video_parser.add_argument("--account", required=True, help="TikTok user-defined account_name")
    upload_video_parser.add_argument("--file", required=True, type=existing_file_path, help="Video file path")
    upload_video_parser.add_argument("--title", required=True, help="Video title/caption")
    upload_video_parser.add_argument("--desc", default="", help="Optional extra caption text")
    upload_video_parser.add_argument("--tags", default="", help="Comma-separated tags, such as tag1,tag2")
    upload_video_parser.add_argument("--schedule", type=schedule_value, help=f"Schedule time in {schedule_help}")
    upload_video_parser.add_argument("--thumbnail", type=existing_file_path, help="Optional thumbnail image path")
    upload_video_parser.add_argument(
        "--proxy",
        default=None,
        help="Optional HTTP/HTTPS/SOCKS5 proxy URL (supports http://user:pass@host:port); empty string forces direct",
    )
    add_runtime_flags(upload_video_parser)


@dataclass(slots=True)
class TikTokVideoUploadRequest:
    account_name: str
    video_file: Path
    title: str
    description: str
    tags: list[str]
    publish_date: datetime | int = 0
    thumbnail_file: Path | None = None
    debug: bool = True
    headless: bool = True
    proxy: str | None = None


async def login_tiktok_account(
    account_name: str, *, headless: bool = False, proxy: str | None = None
) -> dict:
    account_file = resolve_account_file("tiktok", account_name)
    return await tiktok_setup(
        str(account_file),
        handle=True,
        return_detail=True,
        headless=headless,
        proxy=proxy,
    )


async def check_tiktok_account(account_name: str, *, proxy: str | None = None) -> bool:
    account_file = resolve_account_file("tiktok", account_name)
    if not account_file.exists():
        return False
    return await tiktok_cookie_auth(str(account_file), proxy=proxy)


async def upload_tiktok_video(request: TikTokVideoUploadRequest) -> Path:
    account_file = resolve_account_file("tiktok", request.account_name)
    is_ready = await tiktok_setup(str(account_file), handle=False, proxy=request.proxy)
    if not is_ready:
        raise RuntimeError(
            f"TikTok cookie is missing or expired: {account_file}. "
            f"Run `sau tiktok login --account {request.account_name}` first."
        )

    caption = request.title.strip()
    extra_desc = request.description.strip()
    if extra_desc and extra_desc != caption:
        caption = f"{caption} {extra_desc}".strip()

    app = TiktokVideo(
        title=caption,
        file_path=str(request.video_file),
        tags=request.tags,
        publish_date=request.publish_date,
        account_file=str(account_file),
        thumbnail_path=str(request.thumbnail_file) if request.thumbnail_file else None,
        headless=request.headless,
        proxy=request.proxy,
    )
    await app.main()
    return account_file


async def run(args):
    """执行本平台命令。"""
    proxy = getattr(args, "proxy", None)
    if args.action == "login":
        result = await login_tiktok_account(
            args.account, headless=args.headless, proxy=proxy
        )
        if not result["success"]:
            raise RuntimeError(result.get("message", "TikTok login failed"))
        print(f"TikTok login flow completed: {result['account_file']}")
        return 0

    if args.action == "check":
        is_valid = await check_tiktok_account(args.account, proxy=proxy)
        print("valid" if is_valid else "invalid")
        return 0 if is_valid else 1

    if args.action == "upload-video":
        request = TikTokVideoUploadRequest(
            account_name=args.account,
            video_file=args.file,
            title=args.title,
            description=args.desc,
            tags=parse_tags(args.tags),
            publish_date=args.schedule or 0,
            thumbnail_file=args.thumbnail,
            debug=args.debug,
            headless=args.headless,
            proxy=proxy,
        )
        await upload_tiktok_video(request)
        print(f"TikTok video upload submitted: {request.video_file}")
        return 0

    raise RuntimeError(f"Unsupported TikTok action: {args.action}")
