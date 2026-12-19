"""Bundle only allowlisted UI and demo assets, never database files or settings."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from server import ASSETS

root=Path(__file__).resolve().parent
out=root.parent
out.mkdir(exist_ok=True)
with TemporaryDirectory() as tmp:
    flags=[]
    for file in sorted(set(ASSETS.values())|{"classmates.json", "edition.json"}):
        flags.extend(["--add-data",str(root/file)+os.pathsep+"."])
    subprocess.run([sys.executable,"-B","-m","PyInstaller","--noconfirm","--onefile","--log-level","ERROR",
                    "--distpath",str(out),"--specpath",tmp,"--workpath",str(Path(tmp)/"work"),
                    "--exclude-module","playwright","--exclude-module","pytest","--exclude-module","numpy",
                    "--exclude-module","IPython","--exclude-module","pandas","--exclude-module","matplotlib",
                    "--name","TuntunONE",*flags,str(root/"launcher_one.py")],cwd=root,check=True)

