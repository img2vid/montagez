import unittest
from media_editor import parse_time,time_text,move_rows
class EditorTests(unittest.TestCase):
    def test_time(self):
        self.assertAlmostEqual(parse_time('01:02:03.5'),3723.5)
        self.assertEqual(parse_time('1:05'),65)
        self.assertEqual(parse_time('2.5'),2.5)
        self.assertEqual(time_text(65),'00:01:05.00')
        for bad in ['-1','1:60','nan','1:2:3:4']:
            with self.assertRaises(ValueError):parse_time(bad)
    def test_move(self):
        items=['a','b','c','d']
        self.assertEqual(move_rows(items,[1,2],-1),[0,1])
        self.assertEqual(items,['b','c','a','d'])
        self.assertEqual(move_rows(items,[0,1],-1),[0,1])
