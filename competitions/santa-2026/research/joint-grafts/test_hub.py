import unittest
from hub import hubs
from joint import replay
class HubTest(unittest.TestCase):
    def test_shared_new_value_emits_legal_program(self):
        q=([1,3,19], [15,17], 100, 12)
        seed=[['+',0,0,3], ['+',3,3,4], ['+',4,4,5], ['+',5,4,6],
              ['+',6,1,7], ['+',7,3,8]]
        p,m=hubs(q,seed,400)
        self.assertTrue(replay(q,p))
        self.assertLess(len(p),len(seed))
        self.assertTrue(m['accepted'])
        p,m=hubs(q,seed,400,internal=True)
        self.assertTrue(replay(q,p))
        self.assertLessEqual(len(p),len(seed))
