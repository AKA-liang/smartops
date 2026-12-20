import sys, re
sys.stdout.reconfigure(encoding='utf-8')

with open(r"C:\liangtao\opencode\Yewu\sync-worker\main.py", "r", encoding="utf-8") as f:
    content = f.read()

# Find the Phase 2 block and replace everything up to the results query
old = re.compile(
    r'(# ---- Phase 2:.*?\n)'
    r'.*?'
    r'(        last_pid = "0"\n        while True:\n)'
    r'(            # Build filter.*?\n(?:.*?\n)*?)'
    r'(            results = self\._milvus\.query\(\n\s*collection_name="products",\n\s*filter=.*?update_time.*?\n\s*output_fields=\["product_id", "update_time"\],\n\s*limit=5000,\n\s*\))',
    re.DOTALL
)

def replacer(m):
    return (
        m.group(1) +
        '        deleted_count = 0\n'
        '        scanned = 0\n'
        '\n'
        + m.group(2) +
        '            results = self._milvus.query(\n'
        '                collection_name="products",\n'
        '                filter=f\'product_id > "{last_pid}"\',\n'
        '                output_fields=["product_id"],\n'
        '                limit=5000,\n'
        '            )'
    )

content = old.sub(replacer, content)

# Remove force_full references
content = content.replace('gap=gap, force_full=force_full,', 'gap=gap,')

with open(r"C:\liangtao\opencode\Yewu\sync-worker\main.py", "w", encoding="utf-8") as f:
    f.write(content)
print("Patched with regex")