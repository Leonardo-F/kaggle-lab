"""Exercise the generated local file with Chromium and Python's independent verifier.

Run with a Playwright-enabled Python. --puzzles optionally checks three real
archived rows. No solver or thousand-puzzle run is started.
"""
import argparse
import csv
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

SANTA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SANTA / "src"))
from verify import verify

IDS = ("scored_0001", "scored_0126", "scored_0751")


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def check_programs(folder, examples):
    puzzles, programs = [], []
    for i, (puzzle, program) in enumerate(examples):
        key = str(i)
        puzzles.append(dict(id=key, starting_values=json.dumps(puzzle["starting"]),
                            targets=json.dumps(puzzle["targets"]), value_limit=puzzle["limit"], registers=48))
        programs.append(dict(id=key, program=json.dumps(program)))
    pp, sp = folder / "teaching-puzzles.csv", folder / "teaching-programs.csv"
    write_csv(pp, puzzles)
    write_csv(sp, programs)
    return verify(pp, sp)


def check_models(page, folder):
    data = page.evaluate("""() => {
      const good = [], bad = [];
      function add(p, code) {
        (classroomReplay(p, code).ok ? good : bad).push([p, code]);
      }
      for (const a of [false,true]) for (const b of [false,true]) {
        add(originalPuzzle, rewireCandidate(a,b).program);
        for (const first of [103,107]) add(originalPuzzle, scheduledProgram(first,a,b));
        for (const loop of [false,true]) {
          try { add(unionPuzzle, unionCandidate(a,b,loop).program); }
          catch (e) { if (!a || !loop || !e.message.includes("成环")) throw e; }
        }
      }
      for (const start of [...pairedStarts,[7,10,11]]) for (const limit of [107,120])
        for (const q of [9,10,11]) {
          const item = quotientCandidate(start,limit,q);
          if (item.result.ok) add(item.puzzle,item.program);
        }
      const changed = {starting:[3,7], targets:[97,100,107], limit:107};
      const fixed = plans.after.map(line => line.slice()); fixed[2][0] = "-";
      add(changed,fixed); add(changed,plans.after); add({...originalPuzzle,limit:107},plans.before);
      add(originalPuzzle,[["/",0,1,2]]); add(originalPuzzle,[["+",0,47,2]]);
      add(originalPuzzle,[["-",0,1,2]]); add(originalPuzzle,[["+",0,1,48]]);
      return {good,bad};
    }""")
    valid = check_programs(folder, data["good"])
    for case in data["bad"]:
        try:
            check_programs(folder, [case])
        except ValueError:
            continue
        raise AssertionError("Python accepted a classroom rejection")
    return {"accepted": valid["validated"], "rejected": len(data["bad"])}


def subset(src, destination):
    selected = {}
    with src.open(newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            if row["id"] in IDS:
                selected[row["id"]] = row
            if len(selected) == len(IDS):
                break
    assert set(selected) == set(IDS)
    write_csv(destination, [selected[key] for key in IDS])
    return selected


def expect_text(page, selector, text):
    expect(page.locator(selector)).to_contain_text(text)


def layout(page):
    widths = page.evaluate("[document.documentElement.clientWidth,document.documentElement.scrollWidth]")
    assert widths[0] == widths[1], widths


def play_lesson(page):
    page.locator('[data-guess="3"]').click()
    expect_text(page, "#guess-note", "3 步")
    page.select_option("#seed-first", "/")
    page.click("#run-seed")
    expect_text(page, "#seed-result", "无法整除")
    page.select_option("#seed-first", "+")
    page.select_option("#seed-next", "*")
    page.click("#run-seed")
    expect_text(page, "#seed-result", "命中 1/1")
    for _ in range(5):
        page.click("#walk-next")
    expect_text(page, "#coverage", "3 / 3")
    page.click("#walk-prev")
    expect_text(page, "#step-readout", "4 / 5")
    page.click("#walk-reset")
    page.click("#walk-play")
    expect(page.locator("#step-readout")).not_to_have_text("0 / 5")
    page.click("#walk-reset")
    page.locator("#edge-103").check()
    expect_text(page, "#rewire-result", "回放 5 步")
    page.locator("#edge-107").check()
    expect_text(page, "#rewire-result", "回放 4 步")
    page.click('[data-open-plan="after"]')
    page.locator("#walk-slider").press("End")
    expect_text(page, "#step-readout", "4 / 4")
    expect_text(page, "#coverage", "3 / 3")
    page.click("#run-schedule")
    expect_text(page, "#schedule-result", "仍缺目标 107")
    page.check("#schedule-repair")
    page.click("#run-schedule")
    expect_text(page, "#schedule-result", "合法 · 5 步")
    page.select_option("#schedule-order", "107")
    page.select_option("#schedule-dest", "last")
    page.click("#run-schedule")
    expect_text(page, "#schedule-result", "合法 · 4 步")
    page.click("#run-bound")
    expect_text(page, "#bound-result", "1、4、6、9、10、14、21、49")
    expect_text(page, "#bound-result", "最短长度就是 4")
    for button, steps in [("edit-before", 5), ("edit-after", 4)]:
        page.click("#" + button)
        page.click("#run-editor")
        expect_text(page, "#editor-result", f"合法 · {steps} 步")
    page.click("#edit-before")
    page.select_option("#editor-limit", "107")
    page.click("#run-editor")
    expect_text(page, "#editor-result", "第 3 步得到 110")
    page.click("#edit-after")
    page.click("#run-editor")
    expect_text(page, "#editor-result", "合法 · 4 步")
    page.select_option("#editor-goals", "transfer")
    page.click("#run-editor")
    expect_text(page, "#editor-result", "仍缺目标 97")
    editor = page.locator("#program-editor")
    editor.fill(editor.input_value().replace("+ 2 0 0", "- 2 0 0"))
    page.click("#run-editor")
    expect_text(page, "#editor-result", "命中 3/3")
    layout(page)


def play_methods(page):
    page.locator("a[data-methods]").first.click()
    expect(page.locator("#methods-gate")).to_have_attribute("open", "")
    for q, starts, limit, expected in [
            ("9","9,10,13","120","合法 · 2 步"), ("10","9,10,13","120","合法 · 3 步"),
            ("9","3,9,10","120","合法 · 3 步"), ("11","7,10,11","107","乘积 110 超出上限"),
            ("11","7,10,11","120","合法 · 2 步")]:
        page.select_option("#quotient-start", starts)
        page.select_option("#quotient-q", q)
        page.select_option("#quotient-limit", limit)
        page.click("#run-quotient")
        expect_text(page, "#quotient-result", expected)
    for left, right, back, expected in [
            ("solo","solo","chain","合法 · 6 步"), ("via","solo","chain","合法 · 7 步"),
            ("via","via","chain","合法 · 5 步"), ("via","via","loop","依赖成环"),
            ("solo","via","loop","合法 · 5 步")]:
        page.select_option("#path-31", left)
        page.select_option("#path-33", right)
        page.select_option("#path-32", back)
        page.click("#run-union")
        expect_text(page, "#union-result", expected)
    page.select_option("#repair-scope", "both")
    for cap, steps in [("1",6), ("2",6), ("3",5)]:
        page.select_option("#repair-budget", cap)
        page.click("#run-repair")
        expect_text(page, "#repair-result", f"保留 {steps} 步")
    page.select_option("#repair-32", "loop")
    page.click("#run-repair")
    expect_text(page, "#repair-result", "依赖成环")
    expect_text(page, "#repair-result", "保留 5 步")
    page.click("#run-ablation")
    expect_text(page, "#ablation-result", "改善 2 · 持平 1 · 退化 1")
    expect_text(page, "#ablation-result", "左边 4，右边 4")
    page.get_by_role("button", name="复查初值 3、9、10、商 9 的程序", exact=True).click()
    expect_text(page, "#quotient-result", "合法 · 3 步")
    page.select_option("#budget-mode", "extra")
    page.click("#run-ablation")
    expect_text(page, "#ablation-result", "改善 2 · 持平 2 · 退化 0")
    expect_text(page, "#ablation-result", "A+B 用 7 步")
    expect_text(page, "#ablation-result", "左边 4，右边 8")
    expect(page.locator("#evidence-result tbody tr")).to_have_count(2)
    page.select_option("#evidence-filter", "all")
    expect(page.locator("#evidence-result tbody tr")).to_have_count(24)
    page.locator(".methods-article details > summary").first.click()
    page.locator(".methods-article details > summary").last.click()
    page.locator("[data-return-schedule]").click()
    assert page.url.endswith("#schedule")
    layout(page)


def play_simulator(page):
    page.locator("[data-editor-puzzle]").click()
    frame = page.frame_locator("#sim-frame")
    expect(frame.locator("#targets")).to_have_value("97, 100, 107")
    expect(frame.locator("#limit")).to_have_value("107")
    expect(frame.locator("#coverage")).to_have_text("3 / 3", timeout=30000)
    frame.locator("#next").click()
    expect_text(frame, "#step-status", "第 1 /")
    other = []
    for starts, goals, cap in [("2, 3","6, 9","12"), ("7","7","9")]:
        frame.locator("#starting").fill(starts)
        frame.locator("#targets").fill(goals)
        frame.locator("#limit").fill(cap)
        frame.locator("#solve-button").click()
        count = len(goals.split(","))
        expect(frame.locator("#coverage")).to_have_text(f"{count} / {count}", timeout=30000)
        program = json.loads(frame.locator("#raw-json").text_content())
        other.append([dict(starting=list(map(int, starts.split(","))), targets=list(map(int,goals.split(","))),
                           limit=int(cap)), program])
    assert other[-1][1] == []
    frame.locator("#targets").fill("10")
    frame.locator("#solve-button").click()
    expect_text(frame, "#status", "不能超过")
    page.locator('a[data-load-example][href="#simulator"]').last.click()
    expect(frame.locator("#targets")).to_have_value("100, 103, 107")
    expect(frame.locator("#coverage")).to_have_text("3 / 3", timeout=30000)
    frame.locator("#rows .step-link").last.click()
    expect_text(frame, "#progress", "3 / 3")
    actual = json.loads(frame.locator("#raw-json").text_content())
    other.append([dict(starting=[3,7], targets=[100,103,107], limit=120), actual])
    return other


def play_archive(page, puzzle_csv, temp):
    page.locator("[data-history]").click()
    frame = page.frame_locator("#sim-frame")
    expect(frame.locator("#history-pane")).to_have_attribute("open","")
    expect(frame.locator("#replay-version")).to_have_value("v12")
    puzzle_path = temp / "sample-puzzles.csv"
    subset(puzzle_csv, puzzle_path)
    frame.locator("#replay-puzzles").set_input_files(str(puzzle_path))
    expect_text(frame, "#replay-status", "没有本题程序")
    checked = {}
    for version in ("v8","v10"):
        src = next((SANTA/"submissions").glob(f"*-independent-{version}-score-*.csv"))
        archive_path = temp / (version + ".csv")
        rows = subset(src, archive_path)
        stats = verify(puzzle_path, archive_path)
        assert stats["validated"] == len(IDS)
        frame.locator("#replay-" + version).set_input_files(str(archive_path))
        expect(frame.locator("#replay-version")).to_have_value(version)
        lengths = []
        for pid in IDS:
            frame.locator("#replay-id").select_option(pid)
            expect_text(frame, "#replay-status", pid)
            expect_text(frame, "#replay-status", "回放校验通过")
            program = json.loads(rows[pid]["program"])
            expect(frame.locator("#step-count")).to_have_text(str(len(program)))
            frame.locator("#rows .step-link").last.click()
            assert json.loads(frame.locator("#raw-json").text_content()) == program
            lengths.append(len(program))
        checked[version] = lengths
    for empty in ["v11", "v12", "v13", "v14", "v15-rc1", "v15-r21", "v15-r22-dev", "historical-fusion"]:
        frame.locator("#replay-version").select_option(empty)
        expect_text(frame, "#replay-status", "没有本题程序")
        expect(frame.locator("#step-count")).to_have_text("—")
    frame.locator("#replay-new-label").fill("V10 三题复查")
    frame.locator("#replay-add-version button[type=submit]").click()
    frame.locator("#replay-custom-1").set_input_files(str(temp / "v10.csv"))
    expect_text(frame, "#replay-status", "回放校验通过")
    frame.get_by_role("button", name="移除自定义版本 V10 三题复查").click()
    expect(frame.locator("#replay-custom-1")).to_have_count(0)
    width = frame.locator("html").evaluate("e => [e.clientWidth, e.scrollWidth]")
    assert width[0] == width[1], width
    return checked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report",type=Path,default=SANTA/"Santa-2026-Interactive-Report.html")
    parser.add_argument("--chromium",type=Path)
    parser.add_argument("--puzzles",type=Path)
    parser.add_argument("--screenshots",type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as directory, sync_playwright() as pw:
        root = Path(directory)
        isolated = root / "standalone"
        isolated.mkdir()
        target = isolated / "Santa.html"
        shutil.copyfile(args.report,target)
        browser = pw.chromium.launch(executable_path=str(args.chromium) if args.chromium else None,
                                     args=["--disable-dev-shm-usage","--disable-gpu"])
        print("Chromium", browser.version, flush=True)
        for name, width, height in [("desktop",1440,900),("phone",390,844)]:
            mobile = name == "phone"
            context = browser.new_context(offline=True, is_mobile=mobile, has_touch=mobile,
                                          viewport={"width":width,"height":height},reduced_motion="reduce")
            # Block network requests even if file:// navigation resets navigator.onLine.
            context.route(re.compile(r"^https?://"), lambda route: route.abort("internetdisconnected"))
            events, errors = [], []
            context.on("request",lambda req: events.append(req.url))
            page = context.new_page()
            page.on("pageerror",lambda exc: errors.append(str(exc)))
            page.on("console",lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            page.goto(target.as_uri())
            layout(page)
            if args.screenshots:
                page.screenshot(path=args.screenshots/f"{name}-entry.png")
            play_lesson(page)
            play_methods(page)
            if args.screenshots:
                page.locator("#schedule").screenshot(path=args.screenshots/f"{name}-schedule.png")
                page.locator("#ablation").screenshot(path=args.screenshots/f"{name}-ablation.png")
            models = check_models(page,root)
            teaching = check_programs(root,play_simulator(page))
            history = play_archive(page,args.puzzles,root) if args.puzzles else {}
            page.locator("#score-archive > summary").click()
            page.locator(".bar-row").last.click()
            expect_text(page, "#chart-detail","V11")
            layout(page)
            if mobile:
                page.set_viewport_size({"width":320,"height":740})
                layout(page)
                inside = page.frame_locator("#sim-frame").locator("html").evaluate("e => [e.clientWidth,e.scrollWidth]")
                assert inside[0] == inside[1], inside
            unexpected = [url for url in events if url != target.as_uri()
                          and not url.startswith(("blob:", "data:", "about:"))]
            assert not unexpected, unexpected
            assert not errors, errors
            print(json.dumps(dict(viewport=name,width=width,height=height,models=models,
                                  simulator_verified=teaching["validated"],archive=history,
                                  network_requests=len(unexpected),script_errors=len(errors)),
                             ensure_ascii=False),flush=True)
            context.close()
        browser.close()


if __name__ == "__main__":
    main()
