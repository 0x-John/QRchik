"""No secret material is accepted in command line arguments."""
import sys
from pathlib import Path


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--self-test-report":
        from keylock.selftest import run as selftest
        return selftest(sys.argv[2])
    if len(sys.argv) == 2 and sys.argv[1] == "--design-demo":
        from keylock.demo import run as demo
        return demo()
    from keylock.ui import run
    from keylock.storage import vault_path
    return run(vault_path())


if __name__ == "__main__":
    sys.exit(main())
