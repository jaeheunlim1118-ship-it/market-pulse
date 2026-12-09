
import os
import re
import requests

from datetime import datetime, timezone, timedelta
from playwright.sync_api import sync_playwright


# ==========================================
# SETTINGS
# ==========================================

USERNAME = os.environ["THREADS_USERNAME"].strip().lstrip("@")
URL = f"https://www.threads.com/@{USERNAME}"

NTFY_TOPIC = os.environ["NTFY_TOPIC"]
NTFY_TOKEN = os.getenv("NTFY_TOKEN")

NOW = datetime.now(timezone.utc)
CUTOFF = NOW - timedelta(hours=24)


# ==========================================
# TIME PARSING
# ==========================================

def parse_time(value):

    value = value.strip().lower()

    try:
        dt = datetime.fromisoformat(
            value.replace("z", "+00:00")
        )
        if dt.tzinfo:
            return dt
    except ValueError:
        pass

    match = re.fullmatch(r"(\d+)\s*([smhdw])", value)

    if not match:
        return None

    number = int(match.group(1))
    unit = match.group(2)

    units = {
        "s": timedelta(seconds=number),
        "m": timedelta(minutes=number),
        "h": timedelta(hours=number),
        "d": timedelta(days=number),
        "w": timedelta(weeks=number),
    }

    return NOW - units[unit]


# ==========================================
# COLLECT THREADS POSTS
# ==========================================

def collect_posts():

    posts = {}

    with sync_playwright() as p:

        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="en-US")

        page.goto(
            URL,
            wait_until="domcontentloaded",
            timeout=60000
        )

        page.wait_for_timeout(8000)

        unchanged = 0

        for i in range(30):

            previous_count = len(posts)

            links = page.locator(
                "a[href*='/post/']"
            ).evaluate_all(
                "(elements) => elements.map(e => e.href)"
            )

            for link in links:

                match = re.search(
                    rf"/@{USERNAME}/post/([A-Za-z0-9_-]+)",
                    link
                )

                if match:

                    post_id = match.group(1)

                    posts[post_id] = (
                        f"{URL}/post/{post_id}"
                    )

            print(
                f"Scroll {i + 1}: "
                f"{len(posts)} unique posts"
            )

            if len(posts) == previous_count:
                unchanged += 1
            else:
                unchanged = 0

            if unchanged >= 3:
                break

            page.mouse.wheel(0, 2500)
            page.wait_for_timeout(2500)

        if not posts:
            browser.close()
            raise RuntimeError("No post links found.")

        results = []
        extraction_errors = 0

        for post_id, link in posts.items():

            try:

                page.goto(
                    link,
                    wait_until="domcontentloaded",
                    timeout=60000
                )

                page.wait_for_timeout(3000)

                data = page.evaluate(
                    """
                    (username) => {

                        const times = Array.from(
                            document.querySelectorAll('time')
                        );

                        for (const t of times) {

                            const a = t.closest('a');

                            if (
                                a &&
                                a.href.includes(
                                    location.pathname
                                )
                            ) {

                                let node = t.parentElement;

                                for (
                                    let i = 0;
                                    i < 10 && node;
                                    i++
                                ) {

                                    const text = node.innerText || '';

                                    if (
                                        text.includes(username) &&
                                        text.length > 100 &&
                                        node.querySelectorAll('time').length === 1
                                    ) {

                                        return {
                                            time: t.getAttribute('datetime')
                                                || t.innerText,
                                            text: text
                                        };
                                    }

                                    node = node.parentElement;
                                }
                            }
                        }

                        return null;
                    }
                    """,
                    USERNAME
                )

                if not data:
                    print(f"Could not extract: {link}")
                    extraction_errors += 1
                    continue

                published = parse_time(data["time"])

                if not published:
                    print(f"Unknown time: {link}")
                    extraction_errors += 1
                    continue

                if not CUTOFF <= published <= NOW:
                    continue

                text = data["text"].strip()

                results.append({
                    "id": post_id,
                    "text": text,
                    "published": published,
                    "url": link,
                })

            except Exception as error:

                extraction_errors += 1
                print(f"Post error: {error}")

        browser.close()

        print(f"Unique links: {len(posts)}")
        print(f"Recent posts: {len(results)}")
        print(f"Extraction errors: {extraction_errors}")

        if extraction_errors:
            raise RuntimeError(
                "Some posts could not be verified. "
                "Check extraction logs."
            )

        return sorted(
            results,
            key=lambda x: x["published"],
            reverse=True
        )


# ==========================================
# NTFY
# ==========================================

def send_notification(title, message, link):

    headers = {
        "Title": title,
        "Tags": "newspaper",
        "Priority": "default",
        "Click": link,
    }

    if NTFY_TOKEN:
        headers["Authorization"] = (
            f"Bearer {NTFY_TOKEN}"
        )

    response = requests.post(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=message.encode("utf-8"),
        headers=headers,
        timeout=30
    )

    response.raise_for_status()


# ==========================================
# MAIN
# ==========================================

def main():

    posts = collect_posts()

    if not posts:
        print("No new posts in the last 24 hours.")
        return

    for i, post in enumerate(posts, 1):

        message = (
            post["text"]
            + "\n\n"
            + post["url"]
        )

        # Split long Korean posts safely by UTF-8 size.
        chunks = []
        chunk = ""

        for char in message:

            if len((chunk + char).encode("utf-8")) > 3500:
                chunks.append(chunk)
                chunk = ""

            chunk += char

        if chunk:
            chunks.append(chunk)

        for j, part in enumerate(chunks, 1):

            title = (
                f"Threads | @{USERNAME} "
                f"{i}/{len(posts)}"
            )

            if len(chunks) > 1:
                title += f" ({j}/{len(chunks)})"

            send_notification(
                title,
                part,
                post["url"]
            )

        print(f"Notification sent: {post['id']}")


if __name__ == "__main__":
    main()
