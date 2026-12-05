#!/usr/bin/env python3
"""shot.py <url> <out.png> [options] — headless Chromium screenshot via Playwright."""
import argparse
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description='Headless screenshot with Playwright')
    parser.add_argument('url', help='URL to screenshot')
    parser.add_argument('out_png', help='Output PNG path')
    parser.add_argument('--wait-selector', default=None, help='Wait for CSS selector before screenshot')
    parser.add_argument('--full-page', action='store_true', help='Full page screenshot')
    parser.add_argument('--width', type=int, default=1280, help='Viewport width')
    parser.add_argument('--height', type=int, default=800, help='Viewport height')
    parser.add_argument('--login-url', default=None)
    parser.add_argument('--user-selector', default=None)
    parser.add_argument('--password-selector', default=None)
    parser.add_argument('--submit-selector', default=None)
    parser.add_argument('--user', default=None)
    parser.add_argument('--password', default=None)
    args = parser.parse_args()

    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright not installed. Run: pip install playwright && playwright install chromium",
              file=sys.stderr)
        sys.exit(1)

    out_path = Path(args.out_png)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True)
        except PlaywrightError as e:
            msg = str(e)
            if 'Host system is missing' in msg or 'Executable doesn' in msg:
                print(f"STOP: system libraries missing. Run:\n  playwright install-deps chromium\n"
                      f"Or: sudo npx playwright install-deps\nError: {msg}", file=sys.stderr)
                sys.exit(10)
            raise

        ctx = browser.new_context(viewport={'width': args.width, 'height': args.height})
        page = ctx.new_page()

        if args.login_url:
            page.goto(args.login_url, wait_until='networkidle')
            if args.user_selector and args.user:
                page.fill(args.user_selector, args.user)
            if args.password_selector and args.password:
                page.fill(args.password_selector, args.password)
            if args.submit_selector:
                page.click(args.submit_selector)
                page.wait_for_load_state('networkidle')

        page.goto(args.url, wait_until='networkidle')

        if args.wait_selector:
            page.wait_for_selector(args.wait_selector, timeout=15000)

        page.screenshot(path=str(out_path), full_page=args.full_page)
        browser.close()

    print(f"Screenshot saved: {out_path}")


if __name__ == '__main__':
    main()
