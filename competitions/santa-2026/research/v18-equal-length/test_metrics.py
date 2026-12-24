"""Data-independent checks of the instrumentation metric and frozen gate."""
import json
import unittest
from run import metric, program_metric, gate
from algorithms.common import unpack
from algorithms.cone_graph import schedule

def row(targets):
    return dict(starting_values="[2,3]",targets=json.dumps(targets),value_limit="1000",registers="4")

class Metrics(unittest.TestCase):
    def test_min_distance_and_cone(self):
        g={5:("+",2,3),10:("*",5,2),20:("*",10,2),40:("*",20,2),80:("*",40,2),160:("*",80,2),6:("*",2,3)}
        m=metric(row([160]),g)
        self.assertEqual((m["N"],m["D"],m["U"],m["irrelevant"]),(6,3,[5,10,20],1))
        self.assertEqual(metric(row([20,160]),g)["D"],0)
        p=schedule(unpack(row([160])),g,{v:i for i,v in enumerate(g)})
        self.assertEqual(program_metric(row([160]),p)["N"],6)
    def test_duplicate_invalid(self):
        with self.assertRaises(ValueError):
            metric(row([2]),{2:("+",2,3)})
    def test_gate_no_cross_arm_min(self):
        rows=[]
        for i in range(24):
            rows.append(dict(stratum=("independent","bands","compact")[i//8],
                             delta=2 if i<16 else (-1 if i==16 else 0),D_A=2,D_B=1,X=1,N_A=3,N_B=2,
                             switches_B=1,G_A=0,G_B=0,a_A=10,a_B=10,cpu_A=1,cpu_B=1))
        self.assertTrue(gate(rows,{"A":24,"B":24},[])["passed"])
        self.assertFalse(gate(rows,{"A":24,"B":24},[{"id":"drift"}])["passed"])
if __name__=="__main__":unittest.main()
