"""film.mp4 and result.json of a walk into a film under a minute: waiting goes by fast, a line of text says what happens.
  cut.py OUT FILM.mp4 FONT"""
import json, os, subprocess, sys
out, to, font = sys.argv[1:4]
R = json.load(open(os.path.join(out, "result.json"), encoding="utf-8")); marks = dict((w, t) for t, w in R["marks"]); took = {s["step"]: s["seconds"] for s in R["steps"]}
order = ["start", "take", "change", "place", "save", "end"]
say = {"start": "Premiere 里装好 BAE 面板，自动连上", "take": "选中片段，点“用 BAE 编辑”：BAE 里多一个合成，画面盖在原片段上", "change": "在 BAE 里加一行字，Premiere 里自己换上",
       "place": "把 BAE 里的片头“放到时间轴”，声音一起过去", "save": "保存、关掉、再打开：都还在，BAE 里改了照样更新"}
real = {"take": "edited_in_bae", "change": "changed_by_itself", "place": "placed_with_sound"}
long = 55 / (len(order) - 1); parts, n = [], 0
for a, b in zip(order, order[1:]):
    if a not in marks or b not in marks: continue
    t0, t1 = max(0, marks[a] - 0.6), marks[b] - 0.6; speed = max(1, (t1 - t0) / long)
    text = say[a] + (f"（{took[real[a]]:.0f} 秒）" if a in real and took.get(real[a]) else "") + (f"  ×{speed:.1f}" if speed > 1.15 else "")
    file = os.path.join(out, f"say{n}.txt"); open(file, "w", encoding="utf-8").write(text)
    esc = lambda p: p.replace("\\", "/").replace(":", "\\:")
    parts.append(f"[0:v]trim={t0}:{t1},setpts=(PTS-STARTPTS)/{speed},fps=30,drawtext=fontfile='{esc(font)}':textfile='{esc(file)}':fontsize=34:fontcolor=white:box=1:boxcolor=black@0.65:boxborderw=14:x=(w-tw)/2:y=h-th-40[p{n}]"); n += 1
graph = ";".join(parts) + ";" + "".join(f"[p{i}]" for i in range(n)) + f"concat=n={n}:v=1[v]"
subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", os.path.join(out, "film.mp4"), "-filter_complex", graph, "-map", "[v]", "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", to], check=True)
print(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-of", "csv=p=0", to], capture_output=True, text=True).stdout.strip())
