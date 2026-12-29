"""Run in an isolated CloudShell directory with alb29, release29 and watch-staging."""
import hashlib
import json
import os
import subprocess as sp
import sys
import time
from pathlib import Path

import alb29 as a
import release29 as r
from alb29 import check, data, now, save

ROOT = Path.cwd()
CLONE = ROOT / "source"
REMOTE = f"https://git-codecommit.{a.REGION}.amazonaws.com/v1/repos/{a.APP}"
CFG = "app/config.json"
FILES = ("app", "scripts", "systemd", "tests", "appspec.yml", "README.md", ".gitattributes")
AUTH = ("-c", "credential.helper=", "-c", "credential.helper=!aws codecommit credential-helper $@",
        "-c", "credential.UseHttpPath=true")


def git(*args, cwd=CLONE):
    return sp.check_output(["git", *args], cwd=cwd).decode().strip()


def set_config(work, version, blocked=False, healthy=True):
    body = dict(version=version, preinstall_fail=blocked, healthy=healthy)
    (work / CFG).write_text(json.dumps(body) + "\n", encoding="utf-8")
    git("add", "--", CFG, cwd=work)
    git("diff", "--cached", "--check", cwd=work)
    check(git("diff", "--cached", "--name-only", cwd=work) == CFG, "Unexpected change")


def tests(work, log, expect):
    proc = sp.run(["bash", "scripts/predeploy-test.sh"], cwd=work, stdout=sp.PIPE, stderr=sp.STDOUT,
                  env=dict(os.environ, DEPLOYMENT_GROUP_NAME="staging"), text=True)
    Path(log).write_text(proc.stdout)
    check(proc.returncode == expect and "Ran 4 tests" in proc.stdout and "\nOK" in proc.stdout
          and (expect == 42 or "[predeploy] PASS" in proc.stdout), "Review local tests")
    return dict(exitCode=proc.returncode, output=proc.stdout.splitlines())


def prepare():
    check(a.head() == a.BASE and not CLONE.exists(), "Check main or local directory")
    git(*AUTH, "clone", "--single-branch", "--branch", "main", REMOTE, str(CLONE), cwd=ROOT)
    check(git("rev-parse", "HEAD") == a.BASE and git("remote", "get-url", "origin") == REMOTE, "Wrong base")
    git("config", "--local", "user.name", "Nguyễn Quang Vinh")
    git("config", "--local", "user.email", git("log", "-1", "--format=%ae"))
    modes = {s.split("\t")[1]: s.split()[0] for s in git("ls-files", "-s", "scripts/*.sh").splitlines()}
    check(len(modes) == 5 and set(modes.values()) == {"100755"}, "Review hook modes")
    spec = (CLONE / "appspec.yml").read_text()
    check(all(p in spec for p in modes), "AppSpec mismatch")
    set_config(CLONE, r.NEW)
    result = tests(CLONE, "checks29.log", 0)
    git("commit", "-m", "prepare week 4 release for canary")
    commit = git("rev-parse", "HEAD")
    check(git("rev-parse", "HEAD^") == a.BASE and not git("status", "--porcelain"), "Dirty tree")
    info = dict(time=now(), commit=commit, parent=a.BASE, modes=modes, tests=result,
                appSpecSha256=hashlib.sha256(spec.encode()).hexdigest())
    Path("prepared.json").write_text(json.dumps(info, indent=2) + "\n")
    print("Prepared", commit, "5 hooks executable, 4 tests passed")


def stage():
    prepared = json.loads(Path("prepared.json").read_text())
    check(a.idle() and a.head() == a.BASE and git("rev-parse", "HEAD") == prepared["commit"]
          and git("remote", "get-url", "origin") == REMOTE and data["initialResponse"]["http"] == 200,
          "Check baseline before push")
    check(not Path("watch29.log").exists(), "Do not start another watcher")
    data.update(releaseCommit=prepared["commit"], prepared=prepared, beforePush=r.ready(0))
    save()
    with open("watch29.log", "x") as fp:
        process = sp.Popen([sys.executable, "-Bu", "watch-staging.py"], stdout=fp)
        try:
            line = a.wait(lambda: Path(fp.name).read_text().strip(), bool, 50, 1)
            check(json.loads(line)["previous"] == a.BASE and a.head() == a.BASE, "Wrong watcher baseline")
            git(*AUTH, "push", "origin", "main")
        except BaseException:
            process.terminate()
            process.wait(timeout=10)
            raise
        check(process.wait(timeout=990) == 0, "Review watcher log")
    r.staging()


if __name__ == "__main__":
    # Preparation does not write the AWS state while the initial checks run.
    if sys.argv[1] == "prepare":
        prepare()
    else:
        a.execute({"stage": stage})
