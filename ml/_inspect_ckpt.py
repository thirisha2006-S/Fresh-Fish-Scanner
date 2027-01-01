import sys, json, glob, os
try:
    import torch
except Exception as e:
    print("NO_TORCH:", e); sys.exit(0)

print("PYTHON:", sys.executable)
print("TORCH:", torch.__version__)

cands = set()
for root in ["backend/models", "backend", ".", "ml", "artifacts", "mobile"]:
    for p in glob.glob(os.path.join(root, "**", "*.pt"), recursive=True):
        cands.add(p)
print("\nPT_FILES:")
for p in sorted(cands):
    print("  ", p, os.path.getsize(p))

def describe(v):
    if torch.is_tensor(v):
        return f"tensor shape={tuple(v.shape)} dtype={v.dtype}"
    return type(v).__name__

for p in sorted(cands):
    print("\n=====", p)
    try:
        ck = torch.load(p, map_location="cpu", weights_only=False)
    except Exception as e:
        print("  LOAD_ERR:", repr(e)); continue
    print("  top_type:", type(ck).__name__)
    if not isinstance(ck, dict):
        print("  (raw state_dict, entries=", len(ck), ")"); continue
    print("  TOP_KEYS:")
    for k in ck.keys():
        v = ck[k]
        if k == "state_dict":
            print(f"    {k}: state_dict with {len(v)} tensors")
        elif torch.is_tensor(v):
            print(f"    {k}: {describe(v)}")
        elif isinstance(v, (list, tuple)) and len(v) > 20:
            print(f"    {k}: {type(v).__name__} len={len(v)} (first={v[0]!r})")
        else:
            print(f"    {k}: {v!r}"[:400])