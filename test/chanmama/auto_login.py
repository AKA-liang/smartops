"""
蝉妈妈自动登录脚本 — 手机号+密码自动登录，提取 Cookie 保存到 session.json。
用法: python auto_login.py <手机号> <密码>
"""
from local_settings import client_identifiers
import io, sys, json, time, base64, os, shutil
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from pathlib import Path

SESSION_FILE = Path(os.getenv("CHANMAMA_SESSION_FILE", Path(__file__).parent / "capture" / "session.json"))


def auto_login(phone: str, password: str):
    from playwright.sync_api import sync_playwright, TimeoutError as PTimeout

    with sync_playwright() as p:
        browser_path = (
            os.getenv("CHANMAMA_BROWSER_PATH")
            or shutil.which("chromium")
            or shutil.which("chromium-browser")
            or shutil.which("google-chrome")
            or "C:/Program Files/Google/Chrome/Application/chrome.exe"
        )
        launch_kwargs = {"headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]}
        if browser_path:
            launch_kwargs["executable_path"] = browser_path
        browser = p.chromium.launch(**launch_kwargs)
        context = browser.new_context(locale="zh-CN")
        page = context.new_page()

        print(f"正在登录蝉妈妈 (手机号: {phone[:3]}****{phone[-4:]})...")

        try:
            # 1. 关键：设置 localStorage 强制切换到密码登录模式
            #    蝉妈妈默认渲染短信验证码登录页，loginType=1 才切换到密码登录
            page.goto("https://www.chanmama.com/login", wait_until="domcontentloaded", timeout=30000)
            page.evaluate("localStorage.setItem('loginType', '1')")
            page.wait_for_timeout(500)

            # 2. 重新加载，让 Vue 根据 loginType=1 渲染密码登录表单
            page.goto("https://www.chanmama.com/login", wait_until="networkidle", timeout=30000)
            page.wait_for_timeout(2000)

            # 3. 填写手机号 — 密码登录页只有一个输入框，placeholder 是"请输入手机号"
            phone_input = (
                page.query_selector("input[placeholder*='手机']")
                or page.query_selector("input[placeholder*='账号']")
                or page.query_selector("input[type='tel']")
                or page.query_selector("input.phone-input")
            )
            if not phone_input:
                # 兜底：找第一个可见 input
                inputs = page.query_selector_all("input")
                if inputs:
                    phone_input = inputs[0]
            if not phone_input:
                raise Exception("找不到手机号输入框，请检查登录页结构")

            phone_input.click()
            phone_input.fill(phone)
            print("  ✓ 已填写手机号")
            page.wait_for_timeout(500)

            # 4. 填写密码
            pwd_input = (
                page.query_selector("input[type='password']")
                or page.query_selector("input[placeholder*='密码']")
            )
            if not pwd_input:
                # 取第二个 input
                inputs = page.query_selector_all("input")
                if len(inputs) >= 2:
                    pwd_input = inputs[1]
            if not pwd_input:
                raise Exception("找不到密码输入框")

            pwd_input.click()
            pwd_input.fill(password)
            print("  ✓ 已填写密码")
            page.wait_for_timeout(500)

            # 5. 勾选用户协议。未勾选时页面会静默停留在登录态。
            agreement = (
                page.query_selector("text=我已阅读")
                or page.query_selector("text=用户协议")
                or page.query_selector("input[type='checkbox']")
            )
            if agreement:
                try:
                    agreement.click()
                    print("  ✓ 已勾选用户协议")
                    page.wait_for_timeout(300)
                except Exception:
                    print("  - 用户协议可能已勾选，继续...")

            # 6. 点击登录按钮
            login_btn = (
                page.query_selector("button[type='submit']")
                or page.query_selector("button:has-text('登录')")
                or page.query_selector("button:has-text('登 录')")
                or page.query_selector("[class*='login'] button")
            )
            if not login_btn:
                # 找包含"登录"文字的任意可点击元素
                login_btn = page.query_selector("span:has-text('登录')") or page.query_selector("div:has-text('登录')")
                if not login_btn:
                    raise Exception("找不到登录按钮")

            login_btn.click()
            print("  ✓ 已点击登录")

            # 7. 等待跳转 — 登录成功后会重定向到 dashboard 或 bloggerRank
            try:
                page.wait_for_url("**/bloggerRank**", timeout=15000)
                print("  ✓ 已跳转到达人排行页")
            except PTimeout:
                try:
                    page.wait_for_url("**/dashboard**", timeout=10000)
                    print("  ✓ 已跳转到 Dashboard")
                except PTimeout:
                    # 检查是否还有登录按钮（登录失败）
                    if page.query_selector("button:has-text('登录')"):
                        # 查看是否有错误提示
                        error_text = page.query_selector("[class*='error']") or page.query_selector("[class*='tip']")
                        err_msg = error_text.text_content() if error_text else "未知"
                        raise Exception(f"登录失败（可能是密码错误或需要验证码）: {err_msg}")
                    # 没有登录按钮 → 可能已登录成功但还在某个页面上
                    print("  - 未检测到标准跳转，但登录按钮已消失，继续...")

            page.wait_for_timeout(3000)

            # 8. 提取 Cookies
            browser_cookies = context.cookies()
            cookies = {c["name"]: c["value"] for c in browser_cookies}

            token = cookies.get("LOGIN-TOKEN-FORSNS", "")
            if not token:
                raise Exception("登录后未找到 LOGIN-TOKEN-FORSNS Cookie，可能需要验证码")

            # 验证 Token
            parts = token.split(".")
            if len(parts) >= 2:
                payload = parts[1] + "=" * ((4 - len(parts[1]) % 4) % 4)
                data = json.loads(base64.urlsafe_b64decode(payload))
                expire_time = data.get("expire_time", 0)
                exp_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(expire_time))
                days = (expire_time - time.time()) / 86400
                print(f"  ✓ Token 有效: {exp_str} ({days:.1f}天后)")

            # 9. 保存 session。默认不额外请求 API，降低新登录后的风控概率。
            client_headers = {
                **client_identifiers(),
                "x-encrypt-version": "2",
                "x-platform-id": "10000",
            }

            verify_error = ""
            verified = False
            if os.getenv("CHANMAMA_VALIDATE_LOGIN_API", "false").lower() == "true":
                import requests
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept": "application/json, text/plain, */*",
                    "Origin": "https://www.chanmama.com",
                    "Referer": "https://www.chanmama.com/bloggerRank/",
                    **client_headers,
                }
                r = requests.get(
                    "https://api-service.chanmama.com/v5/home/author/search",
                    params={"keyword": "美妆", "page": "1", "size": "1"},
                    headers=headers, cookies=cookies, timeout=15,
                )
                data = r.json()
                if data.get("errCode") == 0:
                    verified = True
                    print(f"  ✓ API 验证通过: {data['data']['list'][0]['nickname']}")
                else:
                    verify_error = f"errCode={data.get('errCode')} {data.get('errMsg','')}"
                    print(f"  - API 验证跳过/失败: {verify_error}")

            session = {
                "cookies": cookies,
                "client_headers": client_headers,
                "verified": verified,
                "verify_error": verify_error,
                "last_login": time.strftime("%Y-%m-%d %H:%M:%S"),
                "auto_login": True,
            }
            SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(SESSION_FILE, "w", encoding="utf-8") as f:
                json.dump(session, f, ensure_ascii=False, indent=2)

            print(f"\n✅ 登录成功！Session 已保存到 {SESSION_FILE}")
            return True

        except Exception as e:
            try:
                SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(SESSION_FILE.parent / "login_failure.png"), full_page=True)
                (SESSION_FILE.parent / "login_failure.txt").write_text(
                    f"url={page.url}\ntitle={page.title()}\nerror={e}\n",
                    encoding="utf-8",
                )
            except Exception:
                pass
            raise

        finally:
            browser.close()


if __name__ == "__main__":
    phone = os.getenv("CHANMAMA_PHONE", "")
    password = os.getenv("CHANMAMA_PASSWORD", "")
    if not phone or not password:
        raise SystemExit("缺少 CHANMAMA_PHONE 或 CHANMAMA_PASSWORD，无法自动登录")

    auto_login(phone, password)
