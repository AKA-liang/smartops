"""在 HAR 的 JS 文件中搜索 AES 解密逻辑和密钥"""
import io, sys, json, re, base64
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

from pathlib import Path
HAR_PATH = Path(__file__).parent / "capture" / "full_2.har"
with open(HAR_PATH, 'r', encoding='utf-8') as f:
    har = json.load(f)

# 收集所有 JS 文件
js_files = []
for entry in har['log']['entries']:
    url = entry['request']['url']
    text = entry['response']['content'].get('text', '')
    if isinstance(text, str) and len(text) > 500 and '.js' in url:
        js_files.append((url, text))

print(f"共 {len(js_files)} 个 JS 文件\n")

# === 1. 搜索特定关键词 ===
keywords = [
    'is_encrypt', 'isEncrypt', 'encryptVersion', 'encrypt_version',
    'decrypt', 'Decrypt', '.AES.', 'aes-', 'aes_', 'CryptoJS',
    'forge', 'cipher', 'decipher', 'CBC', 'x-encrypt',
]
for kw in keywords:
    hits = [(url, text) for url, text in js_files if kw in text]
    if hits:
        print(f"【{kw}】出现在 {len(hits)} 个文件:")
        for url, _ in hits[:3]:
            print(f"  {url.split('/')[-1]}")
        print()

# === 2. 搜索 16/32 字节的 base64 字符串（可能是 AES key） ===
# AES-128 key = 16 bytes, AES-256 = 32 bytes
# base64 encoded: 16 bytes → 24 chars, 32 bytes → 44 chars
print("=" * 60)
print("=== 搜索疑似 AES 密钥的 base64 字符串 ===")
print("(24 或 44 个字符，仅 base64 字符集)\n")

b64_pattern = re.compile(r'["\']([A-Za-z0-9+/]{44})["\']')
for url, text in js_files:
    matches = b64_pattern.findall(text)
    for m in matches[:3]:
        # 过滤掉明显不是 key 的
        if any(c in m for c in ['{', '}', '[', ']', '(', ')']):
            continue
        idx = text.index(m)
        ctx = text[max(0, idx-80):idx+len(m)+100]
        # 检查上下文是否有 "key" / "iv" / "encrypt" 等关键词
        if any(k in ctx.lower() for k in ['key', 'iv', 'encrypt', 'decrypt', 'aes', 'cipher']):
            print(f"Potential key '{m}' in {url.split('/')[-1]}:")
            print(f"  ...{ctx}...")
            print()

# === 3. 找加密相关的函数调用 ===
print("=" * 60)
print("=== 搜索可能包含加密函数的 JS 文件 ===")
print()

# 看看哪些 JS 文件最大（最可能是主逻辑）
sorted_js = sorted(js_files, key=lambda x: len(x[1]), reverse=True)
for url, text in sorted_js[:5]:
    fname = url.split('/')[-1][:80]
    size_kb = len(text) / 1024
    print(f"  {size_kb:.0f}KB  {fname}")

# === 4. 查找 API 拦截器 / 响应处理代码 ===
print()
print("=" * 60)
print("=== 搜索响应拦截器模式 ===")
print()
interceptor_patterns = [
    'responseInterceptor',
    'response.interceptor',
    'interceptors.response',
    'transformResponse',
    'response.use(',
]
for pat in interceptor_patterns:
    for url, text in js_files:
        if pat.lower() in text.lower():
            idx = text.lower().index(pat.lower())
            start = max(0, idx-100)
            end = min(len(text), idx+300)
            print(f"  {pat} in {url.split('/')[-1][:60]}:")
            print(f"    ...{text[start:end]}...")
            print()
