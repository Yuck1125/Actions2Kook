
import json
import os
import time
import uuid
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from pathlib import Path
from datetime import datetime, timezone, timedelta

TOKEN = os.environ["KOOK_PIPE_TOKEN"]

RSS_URL = (
    "https://www.youtube.com/feeds/videos.xml"
    "?channel_id={}"
)

KOOK_URL = (
    "https://www.kookapp.cn/api/v3/message/send-pipemsg"
)
ASSET_URL = "https://www.kookapp.cn/api/v3/asset/create"


CHANNELS_FILE = Path("config/channels.json")
STATE_FILE = Path("state.json")

BEIJING_TZ = timezone(timedelta(hours=8))

ATOM = "{http://www.w3.org/2005/Atom}"
YT = "{http://www.youtube.com/xml/schemas/2015}"
MEDIA = "{http://search.yahoo.com/mrss/}"


def load_json(path, default):
    if not path.exists():
        return default

    return json.loads(
        path.read_text(encoding="utf-8")
    )


def save_state(state):
    STATE_FILE.write_text(
        json.dumps(
            state,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )


def format_datetime(value):
    if not value:
        return ""

    try:
        dt = datetime.fromisoformat(value)

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)

        dt = dt.astimezone(BEIJING_TZ)

        return dt.strftime("%Y-%m-%d %H:%M:%S")

    except (ValueError, TypeError):
        print(f"Invalid datetime: {value}")
        return value


def fetch_videos(channel_id):
    url = RSS_URL.format(
        urllib.parse.quote(channel_id, safe="")
    )

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "YouTube2KOOK/1.0"
        }
    )

    with urllib.request.urlopen(
        request, timeout=30
    ) as response:
        root = ET.fromstring(response.read())

    videos = []

    for entry in root.findall(f"{ATOM}entry"):
        video_id = entry.findtext(
            f"{YT}videoId"
        )

        title = entry.findtext(
            f"{ATOM}title", default="Untitled"
        )

        published = entry.findtext(
            f"{ATOM}published", default=""
        )

        media_group = entry.find(f"{MEDIA}group")

        thumbnail = ""

        if media_group is not None:
            thumbnail_element = media_group.find(
                f"{MEDIA}thumbnail"
            )

            if thumbnail_element is not None:
                thumbnail = thumbnail_element.get("url", "")

            if not video_id:
                continue

        link = entry.find(
            f"{ATOM}link"
        )

        video_url = (
            link.get("href", "")
            if link is not None
            else ""
        )

        if "/shorts/" in video_url:
#             print(f"Skipped Short: {title}")
            continue

        videos.append({
            "id": video_id,
            "title": title,
            "published": published,
            "thumbnail": thumbnail,
            "url": video_url or (
                f"https://www.youtube.com/watch?v={video_id}"
            )
        })

    return videos


def send_to_kook(channel_name, video):
    thumbnail_url = upload_thumbnail(video["thumbnail"])

    payload = {
        "channel_name": channel_name,
        "title": video["title"],
        "published": format_datetime(
            video["published"]
        ),
        "url": video["url"],
        "thumbnail": thumbnail_url
    }

    print(
        "KOOK Request Payload:\n%s",
        json.dumps(payload, ensure_ascii=False, indent=2)
    )
    
    query = urllib.parse.urlencode({
        "access_token": TOKEN
    })

    request = urllib.request.Request(
        f"{KOOK_URL}?{query}",
        data=json.dumps(
            payload,
            ensure_ascii=False
        ).encode("utf-8"),
        headers={
            "Content-Type": "application/json"
        },
        method="POST"
    )

    for attempt in range(3):
        try:
            with urllib.request.urlopen(
                request, timeout=30
            ) as response:
                result = json.loads(response.read())

            if result.get("code") != 0:
                raise RuntimeError(
                    f"KOOK API error: {result}"
                )

            print(f"Sent: {video['title']}")
            return

        except Exception as error:
            print(
                f"Attempt {attempt + 1} failed: {error}"
            )

            if attempt == 2:
                raise

            time.sleep(2 ** attempt)

def upload_thumbnail(image_url):
    request = urllib.request.Request(
        image_url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        image_data = response.read()

    if not image_data:
        raise RuntimeError("Thumbnail download failed")

    boundary = uuid.uuid4().hex

    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="thumbnail.jpg"\r\n'
        "Content-Type: image/jpeg\r\n"
        "\r\n"
    ).encode("utf-8")

    body += image_data
    body += f"\r\n--{boundary}--\r\n".encode("utf-8")

    request = urllib.request.Request(
        ASSET_URL,
        data=body,
        headers={
            "Authorization": (
                f"Bot {os.environ['KOOK_BOT_TOKEN']}"
            ),
            "Content-Type": (
                f"multipart/form-data; boundary={boundary}"
            )
        },
        method="POST"
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read())

    if result.get("code") != 0:
        raise RuntimeError(
            f"KOOK Asset upload failed: {result}"
        )

    thumbnail_url = result["data"]["url"]

    print("Thumbnail uploaded: %s", thumbnail_url)

    return thumbnail_url


def main():
    start_time = time.time()
    print("YouTube2KOOK started")
    channels = load_json(CHANNELS_FILE, [])
    state = load_json(STATE_FILE, {})

    if not channels:
        raise RuntimeError("No channels configured")

    has_error = False
    latest_added = {}

    for channel in channels:
        name = channel["name"]
        channel_id = channel["channel_id"]

        print(f"Checking: {name}")

        try:
            videos = fetch_videos(channel_id)

            if not videos:
                print("No videos found")
                continue

            ids = [video["id"] for video in videos]

            if channel_id not in state:
                state[channel_id] = ids[-100:]
                save_state(state)
                print(f"Initialized: {name}")
                continue

            seen = set(state[channel_id])

            new_videos = [
                video for video in reversed(videos)
                if video["id"] not in seen
            ]

            for video in new_videos:
                send_to_kook(name, video)

                state[channel_id].append(
                    video["id"]
                )

                state[channel_id] = (
                    state[channel_id][-100:]
                )
                
                latest_added[channel_id] = video["id"]

                save_state(state)

        except Exception as error:
            has_error = True
            print(f"Channel failed: {name}: {error}")

            continue

    if os.getenv("GITHUB_REF_NAME") != "main":
        for channel_id, video_id in latest_added.items():
            if (
                state.get(channel_id)
                and state[channel_id][-1] == video_id
            ):
                state[channel_id].pop()

        if latest_added:
            save_state(state)
        print("Non-main branch: latest video IDs reverted")
    
    elapsed = time.time() - start_time

    if has_error:
        print(
            f"YouTube2KOOK finished with errors, elapsed: {elapsed:.2f}s"
        )
        raise RuntimeError("YouTube2KOOK execution failed")

    print(f"YouTube2KOOK finished successfully, elapsed: {elapsed:.2f}s")


if __name__ == "__main__":
    main()
