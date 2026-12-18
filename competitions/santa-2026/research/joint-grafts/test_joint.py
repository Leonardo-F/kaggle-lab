import json
import unittest
from joint import optimize, replay

class GraftTest(unittest.TestCase):
    def test_cone_introduces_shared_missing_value(self):
        q=([1, 3], [15, 17], 100, 12)
        seed=[['+',0,0,2], ['+',2,2,3], ['+',3,3,4], ['+',4,3,5],
              ['+',5,1,6], ['+',6,2,7]]
        # 5 is absent from the seed; both targets share its 15 = 5*3.
        donor=[['+',0,0,2], ['+',1,2,3], ['*',3,1,4], ['+',4,2,5]]
        self.assertTrue(replay(q, seed))
        self.assertTrue(replay(q, donor))
        single, control=optimize(q,seed,[('donor',donor)],'single',200)
        joint, treatment=optimize(q,seed,[('donor',donor)],'joint',200)
        self.assertEqual(len(single),6)
        self.assertEqual(len(joint),4)
        self.assertTrue(replay(q,joint))
        self.assertLessEqual(treatment['evaluations'],200)
        self.assertEqual(sum(p['saving'] for p in treatment['accepted']),2)
    def test_bad_donor_is_rejected(self):
        q=([1],[2],10,2)
        with self.assertRaises(ValueError):
            optimize(q,[['+',0,0,1]],[('bad',[])],'joint',10)
