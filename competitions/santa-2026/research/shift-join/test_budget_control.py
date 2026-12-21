"""Synthetic budget/atomic incumbent regression tests, not competition data."""
import argparse
import ctypes
from unittest.mock import patch
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
import probe as p
from budget_control import ArmBudget, digest

class TestBudget(unittest.TestCase):
    binary=None

    def test_timer_survives_exec_and_preserves_committed_file(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            script=("import os,pathlib; p=pathlib.Path('"+str(d/"incumbent")+"');"
                    "tmp=p.with_suffix('.tmp');tmp.write_text('verified');os.replace(tmp,p);"
                    "tmp.write_text('partial');exec('while True: pass')")
            result,rec=ArmBudget().run([sys.executable,"-c",script],0.20,d,"busy")
            self.assertEqual(rec["exit_reason"],"cpu_guard")
            self.assertLess(rec["child_cpu"],1.0)
            self.assertEqual((d/"incumbent").read_text(),"verified")
            self.assertEqual((d/"incumbent.tmp").read_text(),"partial")

    def test_live_clock_guard_when_child_disables_timer(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            code="import signal; signal.setitimer(signal.ITIMER_PROF,0); exec('while True: pass')"
            _,rec=ArmBudget().run([sys.executable,"-c",code],.25,d,"live-clock")
            self.assertEqual(rec["exit_reason"],"cpu_guard")
            self.assertTrue(rec["supervisor_sent_sigprof"])
            self.assertGreater(rec["max_live_child_cpu"],0)
            self.assertLess(rec["child_cpu"],1.0)

    def test_unexpected_exit_is_not_budget_success(self):
        with TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,"unexpected|bad: 7"):
                ArmBudget().run([sys.executable,"-c","raise SystemExit(7)"],.3,Path(d),"bad")

    def test_regc_deadline_is_cooperative(self):
        if self.binary is None:self.skipTest("pass --binary")
        library=self.binary.with_name("libreg_compiler.so")
        regc=ctypes.CDLL(str(library))
        regc.regc_set_cpu_deadline.argtypes=[ctypes.c_double]
        regc.regc_set_cpu_deadline.restype=None
        q=([2,3],[20],100,48)
        h={5:("+",2,3),10:("*",5,2),20:("+",10,10)}
        regc.regc_set_cpu_deadline(0.0)
        try:
            with patch.object(p,"LIB",library),patch.object(p,"schedule",return_value=None):
                result,method=p.allocate(q,h,{})
            self.assertIsNone(result)
            self.assertEqual(regc.regc_budget_expired(),1)
        finally:regc.regc_set_cpu_deadline(1e18)

    def test_actual_v21_checkpoint_improves_and_replays(self):
        if self.binary is None:self.skipTest("pass --binary")
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            row=dict(id="synthetic_checkpoint",starting_values="[2,3]",targets="[6]",value_limit="100",registers="48")
            base=[["+",0,1,2],["*",0,1,3]]
            p.write(d/"p.csv",[row]);p.write(d/"in.csv",[p.answer(row["id"],base)])
            cmd=[self.binary,"--puzzles",d/"p.csv","--in-csv",d/"in.csv","--out-csv",d/"out.csv",
                 "--time","1","--cpu","--threads","1","--multi-temp","--seed",str(p.F["seed"]),
                 "--budget-checkpoint",d/"incumbent.json","--budget-deadline","0.35"]
            _,rec=ArmBudget().run(cmd,.4,d,"v21",library=self.binary.with_name("libreg_compiler.so"))
            self.assertIn(rec["exit_reason"],["normal","cpu_guard"])
            candidate=json.loads((d/"incumbent.json").read_text())
            self.assertEqual(len(candidate),1)
            self.assertEqual(p.replay(row,candidate),1)
            p.write(d/"candidate.csv",[p.answer(row["id"],candidate)])
            self.assertEqual(p.dual(d/"p.csv",d/"candidate.csv")["python"]["score"],1)

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--binary",type=Path)
    args,rest=parser.parse_known_args()
    TestBudget.binary=args.binary.resolve() if args.binary else None
    unittest.main(argv=[sys.argv[0],*rest])
