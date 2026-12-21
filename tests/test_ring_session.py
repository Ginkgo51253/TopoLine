# -*- coding: utf-8 -*-
import os
import sys
import unittest
from math import cos, sin, pi

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))

from topoline import advanced, joins
from topoline.geometry import Problem
from topoline.model import Sketch, boundary
from topoline.project import decode, encode
from test_advanced import Tube


class RingSessionTest(unittest.TestCase):
    def _loop(self, tube, z, count=12, mirror=True):
        return advanced.section(Sketch(tube), (cos(pi/24), sin(pi/24), z), count, 4, None, mirror)

    def test_first_extrude_connect_and_commit_single_region_with_seams(self):
        tube = Tube()
        base = Sketch(tube)
        session = advanced.RingSession(base)
        self.assertEqual(session.ring_count, 0)
        self.assertIsNone(session.commit())

        # Place first ring: base sketch stays untouched, no region yet.
        loop1 = self._loop(tube, 0.25, 12)
        session.place_first(loop1)
        self.assertEqual(session.ring_count, 1)
        self.assertEqual(session.band_count, 0)
        self.assertFalse(base.points)
        self.assertFalse(base.regions)
        self.assertFalse(session.active_draft.regions)

        # Drag-extrude band 1 with 2 rows: still inside session, base untouched.
        active = session.active_draft
        axis = active.ring_guide.axis
        op = advanced.Extrusion(active, 2, axis)
        offset = (0., 0., 0.30)
        draft1 = op.build(active, offset)
        session.push_extrude(draft1, op, offset, 2)
        self.assertEqual(session.ring_count, 2)
        self.assertEqual(session.band_count, 1)
        self.assertEqual(session.face_count, 24)
        self.assertFalse(base.regions)

        # Click-place ring 3 and auto-connect with 3 rows (Plan A: exact rows).
        loop3 = self._loop(tube, 0.85, 12)
        draft2, res2, ids3, key2 = session.connect_preview(loop3, 3, joins.bridge)
        self.assertEqual(res2.rows, 3)
        session.push_connect(draft2, res2, ids3, key2, loop3, 3)
        self.assertEqual(session.ring_count, 3)
        self.assertEqual(session.band_count, 2)
        self.assertEqual(session.face_count, 24 + 36)
        self.assertFalse(base.regions)

        # Changing rows updates the last connected band live.
        self.assertTrue(session.update_last_rows(2, joins.bridge))
        self.assertEqual(session.face_count, 24 + 24)

        # Commit merges all bands into ONE region and preserves the middle ring as seams.
        middle_ring_ids = set(session.steps[1]['ids'])
        committed = session.commit()
        self.assertEqual(len(committed.regions), 1)
        region = next(iter(committed.regions.values()))
        self.assertEqual(len(region.grid.faces), 48)
        # Band rows are persisted as real Region rules (2 rows per band here).
        self.assertTrue(all(r.fixed and r.amount == 2 for r in region.rules))
        self.assertEqual(committed.selection_kind, 'region')
        self.assertEqual(committed.selected, {region.key})
        # Middle ring edges must be retained as internal seams.
        middle_edges = boundary(list(session.steps[1]['ids']))
        self.assertTrue(middle_edges.issubset(set(region.grid.seams)))
        self.assertTrue(middle_ring_ids.issubset(region.nodes))

        # Round-trip save/load preserves the committed region and internal seams.
        params = (0, 8, 1., 35., 5., .3)
        restored, _ = decode(encode(committed, params), tube)
        self.assertEqual(len(restored.regions), 1)
        r2 = next(iter(restored.regions.values()))
        self.assertEqual(len(r2.grid.faces), 48)
        self.assertEqual(set(r2.grid.seams), set(region.grid.seams))

    def test_update_last_extrude_rows_and_pop(self):
        tube = Tube()
        base = Sketch(tube)
        session = advanced.RingSession(base)
        session.place_first(self._loop(tube, 0.25, 12))
        active = session.active_draft
        op = advanced.Extrusion(active, 1, active.ring_guide.axis)
        draft1 = op.build(active, (0., 0., 0.35))
        session.push_extrude(draft1, op, (0., 0., 0.35), 1)
        self.assertEqual(session.face_count, 12)
        self.assertTrue(session.update_last_rows(4, joins.bridge))
        self.assertEqual(session.face_count, 48)
        # Pop back to the first ring without losing it.
        session.pop()
        self.assertEqual(session.ring_count, 1)
        self.assertEqual(session.band_count, 0)
        single = session.commit()
        self.assertFalse(single.regions)
        self.assertEqual(len(single.nodes), 12)
        self.assertIsNotNone(single.ring_guide)

    def test_odd_count_mismatch_rejected_without_corrupting_session(self):
        tube = Tube()
        base = Sketch(tube)
        session = advanced.RingSession(base)
        session.place_first(self._loop(tube, 0.25, 12))
        loop_odd = self._loop(tube, 0.65, 11, mirror=False)
        with self.assertRaises(Problem) as ctx:
            session.connect_preview(loop_odd, 2, joins.bridge)
        self.assertEqual(ctx.exception.args[0], 'transition_ring')
        self.assertEqual(session.ring_count, 1)
        self.assertEqual(session.band_count, 0)


    def test_rebuild_preserves_ring_circumference_segments(self):
        from topoline import paving
        tube = Tube()
        base = Sketch(tube)
        session = advanced.RingSession(base)
        session.place_first(self._loop(tube, 0.25, 12))
        active = session.active_draft
        op = advanced.Extrusion(active, 4, active.ring_guide.axis)
        draft1 = op.build(active, (0., 0., 0.40))
        session.push_extrude(draft1, op, (0., 0., 0.40), 4)
        committed = session.commit()
        region = next(iter(committed.regions.values()))
        self.assertEqual(len(region.grid.faces), 48)
        # Rebuilding the ring keeps circumference at 1 segment per side (12 x 4 = 48, NOT 192).
        committed.rebuild()
        self.assertEqual(len(region.grid.faces), 48)
        # Updating segment count from 4 to 6 only changes axial rows (12 x 6 = 72).
        rule6 = paving.Rule(6, True, 35., paving.FIXED_RIM, 0)
        committed.set_rules(rule=rule6, targets=[region])
        self.assertEqual(len(region.grid.faces), 72)
        # Round-trip save/load keeps the protection intact.
        restored, _ = decode(encode(committed, (0, 8, 1., 35., 5., .3)), tube)
        restored.selected = set(restored.regions)
        restored.rebuild()
        self.assertEqual(len(next(iter(restored.regions.values())).grid.faces), 72)
        # Multi-band ring (1 row + 2 rows = 36 faces) preserves 1-segment loops on rebuild.
        s2 = Sketch(tube)
        sess2 = advanced.RingSession(s2)
        sess2.place_first(self._loop(tube, 0.25, 12))
        a2 = sess2.active_draft
        op2 = advanced.Extrusion(a2, 1, a2.ring_guide.axis)
        d2 = op2.build(a2, (0., 0., 0.20))
        sess2.push_extrude(d2, op2, (0., 0., 0.20), 1)
        loop3 = self._loop(tube, 0.75, 12)
        d3, r3, ids3, key3 = sess2.connect_preview(loop3, 2, joins.bridge)
        sess2.push_connect(d3, r3, ids3, key3, loop3, 2)
        c2 = sess2.commit()
        reg2 = next(iter(c2.regions.values()))
        self.assertEqual(len(reg2.grid.faces), 36)
        c2.rebuild()
        self.assertEqual(len(reg2.grid.faces), 36)


if __name__ == '__main__':
    unittest.main()
