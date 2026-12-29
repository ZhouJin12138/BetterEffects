"""Another program gives the open BAE a script, as it would After Effects (`AfterFX.exe -r file.jsx`).

    python tools/windows/scripts_from_outside.py path/to/bae.exe out_folder [project.aep]

The script runs in the BAE that is open and leaves it where it is (also minimized); with a question on the
screen it waits until that is answered; an address instead of a file is refused; the log has the whole path.
See bae_window.py: only for a computer nobody uses.
"""

import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bae_window import ENTER, U, Results, press, start, until  # noqa: E402

WRITE = {"scripting_expressions.allow_scripts_to_write_files": True}
# Says next to itself that it ran.
SAYS = ("var f = new File($.fileName + '.ran'); f.encoding = 'UTF-8'; f.open('w'); "
        "f.write(app.project.numItems + ' ' + $.fileName); f.close();")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    exe, out, results = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), Results()
    bae = start(exe, out, WRITE)
    folder = os.path.join(out, "their scripts 脚本")
    os.makedirs(folder, exist_ok=True)

    def give(*arguments):
        done = subprocess.run([exe, *arguments], env={**os.environ, "BAE_HOME": bae.home},
                              capture_output=True, timeout=60)
        return done.returncode

    def script(name):
        file = os.path.join(folder, name)
        for old in (file, file + ".ran"):
            if os.path.exists(old):
                os.remove(old)
        with open(file, "w", encoding="utf-8") as to:
            to.write(SAYS)
        return file, lambda: os.path.exists(file + ".ran") and open(file + ".ran", encoding="utf-8").read()

    # The welcome page gives way.
    file, ran = script("one 一.jsx")
    code = give("-r", file)
    results.add(code == 0 and until(ran, 60, None), f"-r runs the file in the BAE that is open: {ran()}")
    file, ran = script("two.jsx")
    results.add(give("-ro", file) == 0 and until(ran, 30, None), "so does -ro")
    note = os.path.join(folder, "text.txt").replace("\\", "/")
    source = f"var f = new File({json.dumps(note)}); f.open('w'); f.write('said'); f.close();"
    results.add(give("-s", source) == 0 and until(lambda: os.path.exists(note), 30, None), "-s runs a text")

    U.ShowWindow(bae.window, 6)
    time.sleep(2)
    file, ran = script("three.jsx")
    give("-r", file)
    results.add(until(ran, 30, None) and U.IsIconic(bae.window), "minimized, it runs and stays minimized")
    U.ShowWindow(bae.window, 9)
    time.sleep(2)
    bae.front()

    # A question on the screen.
    give("-s", "alert('A question of a script');")
    time.sleep(4)
    bae.shot("question")
    file, ran = script("four.jsx")
    give("-r", file)
    time.sleep(6)
    waited = not ran()
    bae.front()
    press(ENTER)
    results.add(waited and until(ran, 30, None), f"while a question is open it waits (it did: {waited}), then it runs")
    bae.shot("answered")

    results.add(give("-r", "https://example.com/x.jsx") != 0, "an address is refused")
    with open(bae.log.name, encoding="utf-8", errors="replace") as log:
        text = log.read()
    results.add(all(os.path.join(folder, n) in text for n in ("one 一.jsx", "four.jsx")), "the log has the whole path")
    results.end(bae)


if __name__ == "__main__":
    main()
