import sys, json, traceback
from pathlib import Path

if len(sys.argv)==3 and sys.argv[1]=='--worker':
    from worker import render
    try:
        render(json.loads(Path(sys.argv[2]).read_text(encoding='utf-8')))
    except Exception:
        traceback.print_exc()
        sys.exit(1)
else:
    from studio import App
    App().mainloop()
