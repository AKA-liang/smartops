"""在 HAR 的 JS 文件中深度搜索 AES 解密逻辑——用多个维度搜索"""
import io, sys, json, re, base64
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
from pathlib import Path
from collections import Counter

HAR_PATH = Path(__file__).parent / "capture" / "full_2.har"
with open(HAR_PATH, 'r', encoding='utf-8') as f:
    har = json.load(f)

js_files = []
for entry in har['log']['entries']:
    url = entry['request']['url']
    text = entry['response']['content'].get('text', '')
    if isinstance(text, str) and len(text) > 1000 and '.js' in url:
        js_files.append((url, text))

print(f"共 {len(js_files)} 个 JS 文件\n")

# === 策略1: 搜已知 AES 库的特征字符串 ===
known_patterns = {
    "CryptoJS": ["CryptoJS", "e.enc.Hex", "e.mode.CBC", "e.pad.Pkcs7"],
    "Forge": ["forge.cipher", "forge.aes", "forge.util.decode64"],
    "asmCrypto": ["asmCrypto", "aes_cbc", "AES_CBC"],
    "JSEncrypt": ["JSEncrypt", "jsencrypt"],
    "aes-js": ["aesjs", "aes-js"],
    "Custom AES": ["subBytes", "shiftRows", "mixColumns", "addRoundKey"],
    "Base64 + CBC": ["CBC", "PKCS7", "Pkcs7", "Mode_CBC"],
}

for lib_name, patterns in known_patterns.items():
    for url, text in js_files:
        for pat in patterns:
            if pat in text:
                count = text.count(pat)
                if count > 0:
                    print(f"[{lib_name}] {pat} x{count} in {url.split('/')[-1][:60]}")
                    # 找到所有出现位置的上下文
                    for m in re.finditer(re.escape(pat), text):
                        start = max(0, m.start()-200)
                        end = min(len(text), m.end()+300)
                        ctx = text[start:end]
                        # 只打印这一段里看起来相关的部分
                        # 找附近的字符串
                        strings_nearby = re.findall(r'["\']([^"\']{8,64})["\']', ctx)
                        if strings_nearby:
                            print(f"  nearby strings: {strings_nearby[:5]}")
                        print(f"  ctx: ...{ctx[:500]}...")
                        print()
                        break  # 只显示第一个出现位置
                    break

# === 策略2: 搜 function 调用模式 (x.apply(y, z) 形式的解密)  ===
print("\n=== 策略2: 搜索可能的解密函数调用模式 ===")
for url, text in js_files:
    # 找类似 decrypt(t) 或 .decrypt(t) 的调用
    matches = list(re.finditer(r'(decrypt|Decrypt)\s*[\s(]', text))
    if matches:
        print(f"{url.split('/')[-1][:60]}: {len(matches)} 个 decrypt 调用")

# === 策略3: 搜 base64 => JSON => data.is_encrypt 这种数据流 ===
print("\n=== 策略3: 搜索 is_encrypt 相关的处理逻辑 ===")
for url, text in js_files:
    if 'encrypt' in text.lower() and ('data' in text.lower()):
        # 找包含 encrypt 的函数定义上下文
        lines = text.split('\n')
        for i, line in enumerate(lines):
            if 'encrypt' in line.lower():
                start = max(0, i-5)
                end = min(len(lines), i+10)
                context_block = '\n'.join(lines[start:end])
                if len(context_block) > 50:
                    print(f"\n  {url.split('/')[-1][:50]} line {i}:")
                    print(f"  {context_block[:400]}")
                    break  # 只显示第一个

# === 策略4: 找所有包含 "key" 的 base64 字符串赋值 ===
print("\n=== 策略4: 找包含 key 的赋值上下文 ===")
for url, text in js_files:
    # 找类似 key:"xxxx" 或 key="xxxx" 的模式
    matches = re.findall(
        r'(?:encrypt)?(?:decrypt)?[Kk]ey\s*[:=]\s*["\']([A-Za-z0-9+/=]{16,})["\']',
        text
    )
    if matches:
        print(f"{url.split('/')[-1][:50]}: keys={matches[:5]}")

    # 找 key: 后面跟 base64 的模式（更多种写法）
    matches2 = re.findall(
        r'["\'](?:key|Key|KEY|secret|Secret)["\']\s*[:=]\s*["\']([^"\']{16,})["\']',
        text
    )
    if matches2:
        print(f"  secret keys: {matches2[:5]}")

# === 策略5: 统计所有 32 字节 / 16 字节的 base64 字符串 ===
print("\n=== 策略5: 统计可能的 base64 密钥 ===")
b64_44 = re.findall(r'["\']([A-Za-z0-9+/]{43,44}=?)["\']', '\n'.join([t for _,t in js_files[:3]]))
b64_24 = re.findall(r'["\']([A-Za-z0-9+/]{23,24}=?)["\']', '\n'.join([t for _,t in js_files[:3]]))
print(f"  44-char base64: {len(b64_44)} 个")
print(f"  24-char base64: {len(b64_24)} 个")
if b64_44:
    # 去重后显示
    unique_44 = list(set(b64_44))
    print(f"  去重后: {len(unique_44)} 个")
    for s in unique_44[:10]:
        print(f"    {s}")
