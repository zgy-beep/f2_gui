import asyncio

from f2.apps.douyin.handler import DouyinHandler

kwargs = {
    "headers": {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0",
        "Referer": "https://www.douyin.com/",
    },
    "proxies": {"http://": None, "https://": None},
    "cookie": "YOUR_COOKIE_HERE",
}


async def main():
    handler = DouyinHandler(kwargs)
    live = await handler.fetch_user_live_videos_by_room_id(
        room_id="7603250785270418239"
    )
    print("=================_to_raw================")
    raw_data = live._to_raw()
    print(raw_data)

    web_rid = raw_data.get("data", {}).get("room", {}).get("owner", {}).get("web_rid")
    if not web_rid:
        print("未获取到web_rid")
        return

    print(f"解析得到web_rid: {web_rid}")
    live_web = await handler.fetch_user_live_videos(webcast_id=web_rid)
    print("=================web_rid_live================")
    print(live_web._to_raw())


if __name__ == "__main__":
    asyncio.run(main())
