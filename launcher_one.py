"""Windows entry point: offline home by default; --accounts for the isolated service."""
import sys
from server import main

if __name__=="__main__":
    if "--accounts" in sys.argv:
        sys.argv.remove("--accounts")
    else:
        if "--demo" not in sys.argv:
            sys.argv.append("--demo")
    main()

