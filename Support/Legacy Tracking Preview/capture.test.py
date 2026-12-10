"""Check optical-flow scheduling without opening camera or microphone devices."""

from threading import Event, Thread
from time import perf_counter
from types import SimpleNamespace
import unittest

import cv2
import numpy as np

import capture


class AnchorWakeupTest(unittest.TestCase):
    def test_late_anchor_uses_latest_frame_without_duplicate_publication(self):
        cv2.setNumThreads(1)
        frames = capture.LatestFrame()
        image = np.random.default_rng(7).integers(0, 255, (160, 320, 3), dtype=np.uint8)
        points = [SimpleNamespace(x=.5, y=.5) for _ in range(478)]
        indices = [33, 263, 13, 14, 61, 291, 159, 145, 386, 374, 133, 362]
        positions = [(.35, .35), (.65, .35), (.49, .65), (.49, .68),
                     (.44, .65), (.56, .65), (.40, .34), (.40, .38),
                     (.60, .34), (.60, .38), (.45, .35), (.55, .35)]
        for index, (x, y) in zip(indices, positions):
            points[index] = SimpleNamespace(x=x, y=y)
        baseline = {'blinkLeft': .1, 'blinkRight': .2}
        timestamp = perf_counter()
        frames.number = 3
        frames.value = 3, timestamp, image
        waiting = Event()
        refreshed = Event()
        first = Event()
        second = Event()
        stop = Event()
        received = []
        original_after = frames.after
        original_emit = capture.emit

        def observe_wait(number, anchor_number=None):
            if number == 3 and anchor_number == -1:
                waiting.set()
            if number == 3 and anchor_number == 2:
                refreshed.set()
            return original_after(number, anchor_number)

        def receive(event, **data):
            if event == 'face_flow':
                received.append(data)
                (first if len(received) == 1 else second).set()

        frames.after = observe_wait
        capture.emit = receive
        worker = Thread(target=capture.read_face_flow, args=(stop, frames, cv2, 0), daemon=True)
        worker.start()
        try:
            self.assertTrue(waiting.wait(2), 'Flow did not consume the existing frame.')
            frames.set_face_anchor((1, timestamp - .1, image, points, baseline))
            self.assertTrue(first.wait(2), 'A late anchor did not wake flow for the existing frame.')
            self.assertEqual(len(received), 1)

            frames.set_face_anchor((2, timestamp - .05, image, points, baseline))
            self.assertTrue(refreshed.wait(2), 'The replacement anchor was not processed.')
            self.assertEqual(len(received), 1, 'One captured frame was published twice.')

            with frames.condition:
                frames.number = 4
                frames.value = 4, timestamp + .033, image
                frames.condition.notify_all()
            self.assertTrue(second.wait(2))
            self.assertEqual(len(received), 2)
            self.assertLess(received[0]['captured_at_ms'], received[1]['captured_at_ms'])
            self.assertLessEqual(max(row['forward_backward_error_px'] for row in received), 1)
        finally:
            stop.set()
            worker.join(2)
            capture.emit = original_emit
            self.assertFalse(worker.is_alive())


if __name__ == '__main__':
    unittest.main()
