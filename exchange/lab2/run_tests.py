import subprocess
import sys

folders = [".", "tests/empty", "tests/no_cross", "tests/fifo", "tests/levels",
           "tests/cancel", "tests/sweep", "tests/my_test"]

for folder in folders:
    back = "" if folder == "." else "../../"
    result = subprocess.run([sys.executable, back + "my_book.py"],
                            cwd=folder, capture_output=True, text=True)
    with open(folder + "/expected.txt") as file:
        want = file.read()
    if result.stdout.strip() == want.strip():
        print("PASS", folder)
    else:
        print("FAIL", folder)
        print(result.stdout, result.stderr)