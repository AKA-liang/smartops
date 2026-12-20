"""调试版本：显示登录页面状态"""
import io, sys, json, time, base64, os
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from pathlib import Path

SESSION_FILE = Path(__file__).parent / "capture" / "session.json"
phone = os.getenv("CHANMAMA_PHONE", "")
password = os.getenv("CHANMAMA_PASSWORD", "")
if not phone or not password:
    raise SystemExit("缺少 CHANMAMA_PHONE 或 CHANMAMA_PASSWORD，无法调试登录")

from playwright.sync_api import sync_playwright, TimeoutError as PTimeout

with sync_playwright() as p:
    browser = p.chromium.launch(
        headless=False,
        executable_path="C:/Program Files/Google/Chrome/Application/chrome.exe",
    )
    context = browser.new_context(locale="zh-CN")
    page = context.new_page()

    print(f"正在登录蝉妈妈 (手机号: {phone[:3]}****{phone[-4:]})...")

    # 1. 设置 loginType=1 强制密码登录
    page.goto("https://www.chanmama.com/login", wait_until="domcontentloaded", timeout=30000)
    page.evaluate("localStorage.setItem('loginType', '1')")
    page.wait_for_timeout(500)
    page.goto("https://www.chanmama.com/login", wait_until="networkidle", timeout=30000)
    page.wait_for_timeout(3000)

    # 截图看表单结构
    page.screenshot(path=str(Path(__file__).parent / "debug_login.png"))
    title = page.title()
    print(f"页面标题: {title}")
    print(f"当前URL: {page.url}")

    # 列出所有 input
    inputs = page.query_selector_all("input")
    for i, el in enumerate(inputs):
        print(f"  input[{i}]: type={el.get_attribute('type')}, placeholder={el.get_attribute('placeholder')}, maxlength={el.get_attribute('maxlength')}")

    # 列出所有 button
    buttons = page.query_selector_all("button")
    for i, el in enumerate(buttons):
        print(f"  button[{i}]: text={el.text_content()[:50]}")

    # 找电话输入
    phone_input = page.query_selector("input[placeholder*='手机']")
    if not phone_input:
        # 可能placeholder不同，试试全部
        for el in inputs:
            ph = el.get_attribute("placeholder") or ""
            if "手机" in ph or "号" in ph:
                phone_input = el
                break
    if not phone_input and inputs:
        phone_input = inputs[0]  # 密码登录页只有一个输入就是手机号

    if phone_input:
        phone_input.click()
        phone_input.fill(phone)
        print(f"✓ 已填写手机号到 input[placeholder='{phone_input.get_attribute('placeholder')}']")
    else:
        print("✗ 没找到手机号输入框")

    # 找密码输入
    pwd_inputs = page.query_selector_all("input[type='password']")
    if pwd_inputs:
        pwd_inputs[0].click()
        pwd_inputs[0].fill(password)
        print("✓ 已填写密码")
    elif len(inputs) >= 2:
        inputs[1].click()
        inputs[1].fill(password)
        print(f"✓ 已填写密码到第二个 input")
    else:
        print("✗ 没找到密码输入框")

    # 截图填完表单后
    page.screenshot(path=str(Path(__file__).parent / "debug_filled.png"))

    # 找登录按钮
    login_btn = None
    for b in buttons:
        t = b.text_content().strip()
        if "登录" in t:
            login_btn = b
            break
    if not login_btn:
        # 找 span/div 包含登录
        login_btn = page.query_selector("span:has-text('登录')") or page.query_selector("div:has-text('登录')")

    if login_btn:
        login_btn.click()
        print(f"✓ 已点击登录按钮: {login_btn.text_content().strip()}")
    else:
        print("✗ 没找到登录按钮")

    page.wait_for_timeout(5000)

    # 截图登录后状态
    page.screenshot(path=str(Path(__file__).parent / "debug_after_login.png"))
    print(f"登录后 URL: {page.url}")
    print(f"登录后标题: {page.title()}")

    # 检查错误提示
    error_el = page.query_selector("[class*='error']") or page.query_selector("[class*='tip']") or page.query_selector(".el-message")
    if error_el:
        print(f"错误提示: {error_el.text_content()}")

    # 检查 cookie
    cookies = context.cookies()
    token = next((c["value"] for c in cookies if c["name"] == "LOGIN-TOKEN-FORSNS"), "")
    if token:
        print(f"✓ 已获取 LOGIN-TOKEN-FORSNS")
    else:
        print(f"✗ 未找到 LOGIN-TOKEN-FORSNS, 现有 cookies: {[c['name'] for c in cookies]}")

    print("\n截图已保存: debug_login.png, debug_filled.png, debug_after_login.png")
    print("浏览器保持打开 10 秒，检查页面状态...")
    time.sleep(10)
    browser.close()
