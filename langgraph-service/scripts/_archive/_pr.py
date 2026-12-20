import sys
sys.stdout.reconfigure(encoding='utf-8')

with open(r"C:\liangtao\opencode\Yewu\sync-worker\main.py", "r", encoding="utf-8") as f:
    lines = f.readlines()

# Find the Phase 2 section and replace up to the results query
phase2_start = None
results_line = None
for i, line in enumerate(lines):
    if 'Phase 2: Validate recently changed records' in line:
        phase2_start = i
    if phase2_start and 'results = self._milvus.query(' in line and 'update_time' in line:
        results_line = i
        break

if phase2_start and results_line:
    # Replace from phase2_start to results_line
    new_block = [
        '        # ---- Phase 2: Full scan all products, remove stale ones ----\n',
        '        deleted_count = 0\n',
        '        scanned = 0\n',
        '\n',
        '        last_pid = "0"\n',
        '        while True:\n',
        '            results = self._milvus.query(\n',
        '                collection_name="products",\n',
        '                filter=f\'product_id > "{last_pid}"\',\n',
        '                output_fields=["product_id"],\n',
        '                limit=5000,\n',
        '            )\n',
    ]
    lines[phase2_start:results_line+1] = new_block
    
    # Fix the logger line that references force_full
    for j in range(results_line + 1, min(results_line + 100, len(lines))):
        if 'force_full=force_full' in lines[j]:
            lines[j] = lines[j].replace('gap=gap, force_full=force_full,', 'gap=gap,')
            break

with open(r"C:\liangtao\opencode\Yewu\sync-worker\main.py", "w", encoding="utf-8") as f:
    f.writelines(lines)
print(f"Patched: lines {phase2_start}-{results_line}")