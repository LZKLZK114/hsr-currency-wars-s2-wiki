"""Check the public HoYoLAB announcement and version-update records."""

import argparse
import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
API = "https://bbs-api-os.hoyolab.com/community/post/wapi/getPostFull"
POSTS = {"season": "47271769", "version": "47394097"}


def fetch(post_id):
    response = requests.get(API, params={"post_id": post_id}, timeout=25)
    response.raise_for_status()
    payload = response.json()
    if payload.get("retcode") != 0:
        raise ValueError(f"HoYoLAB did not return public post {post_id}")
    post = payload["data"]["post"]["post"]
    if str(post["post_id"]) != post_id or post["game_id"] != 6:
        raise ValueError(f"Unexpected post identity for {post_id}")
    return post, BeautifulSoup(post["content"], "html.parser").get_text(" ", strip=True)


def number(pattern, text):
    match = re.search(pattern, text)
    return int(match[1].replace(",", "")) if match else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, help="Write the factual result as JSON")
    args = parser.parse_args()
    posts = {key: fetch(post_id) for key, post_id in POSTS.items()}
    data = {
        key: {"postId": post["post_id"], "title": post["subject"],
              "url": f"https://www.hoyolab.com/article/{post['post_id']}"}
        for key, (post, _) in posts.items()
    }
    season_text = posts["season"][1]
    opening = re.search(r"Version 4\.7 update on (\d{4}/\d\d/\d\d)", season_text)
    data["season"]["facts"] = {
        "startDate": opening[1].replace("/", "-") if opening else None,
        "jadePreview": number(r"Stellar Jade\s*×\s*([\d,]+)", season_text),
        "announcedEmployees": number(r"\b(\d+) entirely new employees", season_text),
        "announcedBonds": number(r"\b(\d+) new Bonds", season_text),
        "resetWording": "weekly" if "reset every week on Monday at 04:00" in season_text else None,
    }
    if not all(value is not None for value in data["season"]["facts"].values()):
        raise ValueError("The official announcement format changed. Review before importing.")
    content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(content, encoding="utf-8")
    else:
        print(content, end="")


if __name__ == "__main__":
    main()
