#!/usr/bin/env python
#
# Copyright 2008,2010,2013,2020 Free Software Foundation, Inc.
# Copyright 2026 Marcus Müller
#
# This file is part of GNU Radio
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
#


from gnuradio import gr, gr_unittest, blocks
import pmt

import numpy
import os
import struct
import tempfile
import wave
from os.path import getsize

g_in_file = os.path.join(os.getenv("srcdir"), "test_16bit_1chunk.wav")
g_in_file_normal = os.path.join(
    os.getenv("srcdir"),
    "test_16bit_1chunk_normal.wav")
g_in_file_mp3 = os.path.join(os.getenv("srcdir"), "test_no_info_frame.mp3")
g_extra_header_offset = 36
g_extra_header_len = 22


class test_wavefile(gr_unittest.TestCase):

    def setUp(self):
        self.tb = gr.top_block()

    def tearDown(self):
        self.tb = None

    def test_001_checkwavread(self):
        wf = blocks.wavfile_source(g_in_file)
        self.assertEqual(wf.sample_rate(), 8000)

    def test_002_checkwavcopy(self):
        infile = g_in_file
        outfile = "test_out.wav"

        wf_in = blocks.wavfile_source(infile)
        wf_out = blocks.wavfile_sink(outfile,
                                     wf_in.channels(),
                                     wf_in.sample_rate(),
                                     blocks.FORMAT_WAV,
                                     blocks.FORMAT_PCM_16)
        self.tb.connect(wf_in, wf_out)
        self.tb.run()
        wf_out.close()

        # Test file validity.
        try:
            with wave.open(infile, 'rb') as f:
                pass
            with wave.open(outfile, 'rb') as f:
                pass
        except BaseException:
            raise AssertionError('Invalid WAV file')

        # we're losing all extra header chunks
        self.assertEqual(
            getsize(infile) -
            g_extra_header_len,
            getsize(outfile))

        with open(infile, 'rb') as f:
            in_data = bytearray(f.read())
        with open(outfile, 'rb') as f:
            out_data = bytearray(f.read())

        os.remove(outfile)

        # Ignore size field:
        in_data[4:8] = b'\x00\x00\x00\x00'
        out_data[4:8] = b'\x00\x00\x00\x00'

        # cut extra header chunks from input file
        self.assertEqual(in_data[:g_extra_header_offset] +
                         in_data[g_extra_header_offset +
                                 g_extra_header_len:], out_data)

    def test_003_checkwav_append_copy(self):
        infile = g_in_file_normal
        outfile = "test_out_append.wav"

        # 1. Copy input to output
        from shutil import copyfile
        copyfile(infile, outfile)

        # 2. append copy
        wf_in = blocks.wavfile_source(infile)
        wf_out = blocks.wavfile_sink(outfile,
                                     wf_in.channels(),
                                     wf_in.sample_rate(),
                                     blocks.FORMAT_WAV,
                                     blocks.FORMAT_PCM_16,
                                     True)
        self.tb.connect(wf_in, wf_out)
        self.tb.run()
        wf_out.close()

        # 3. append halved copy
        self.tb.disconnect_all()
        wf_in = blocks.wavfile_source(infile)
        halver = blocks.multiply_const_ff(0.5)
        wf_out = blocks.wavfile_sink(outfile,
                                     wf_in.channels(),
                                     wf_in.sample_rate(),
                                     blocks.FORMAT_WAV,
                                     blocks.FORMAT_PCM_16,
                                     True)
        self.tb.connect(wf_in, halver, wf_out)
        self.tb.run()
        wf_out.close()

        # Test file validity and read data.
        try:
            # In
            with wave.open(infile, 'rb') as w_in:
                in_params = w_in.getparams()
                data_in = wav_read_frames(w_in)
            # Out
            with wave.open(outfile, 'rb') as w_out:
                out_params = w_out.getparams()
                data_out = wav_read_frames(w_out)
        except BaseException:
            raise AssertionError('Invalid WAV file')

        # Params must be equal except in size:
        expected_params = in_params._replace(nframes=3 * in_params.nframes)
        self.assertEqual(out_params, expected_params)

        # Part 1
        self.assertEqual(data_in, data_out[:len(data_in)])

        # Part 2
        self.assertEqual(data_in, data_out[len(data_in):2 * len(data_in)])

        # Part 3
        data_in_halved = [int(round(d / 2)) for d in data_in]
        self.assertEqual(data_in_halved, data_out[2 * len(data_in):])

        os.remove(outfile)

    def test_003_checkwav_append_non_existent_should_error(self):
        outfile = "no_file.wav"

        with self.assertRaisesRegex(RuntimeError, "Can't open WAV file."):
            blocks.wavfile_sink(
                outfile,
                1,
                44100,
                blocks.FORMAT_WAV,
                blocks.FORMAT_PCM_16,
                True)

        os.remove(outfile)

    def test_004_automatic_reopen_after_stop(self):
        infile = g_in_file_normal
        outfile = "test_out_append.wav"

        # 1. Copy input to output
        wf_in1 = blocks.wavfile_source(infile)
        wf_out = blocks.wavfile_sink(outfile,
                                     wf_in1.channels(),
                                     wf_in1.sample_rate(),
                                     blocks.FORMAT_WAV,
                                     blocks.FORMAT_PCM_16,
                                     False)
        self.tb.connect(wf_in1, wf_out)
        self.tb.run()

        # 2. lock and reconfigure to append the same copy again
        self.tb.lock()
        self.tb.disconnect(wf_in1, wf_out)
        wf_in2 = blocks.wavfile_source(infile)
        self.tb.connect(wf_in2, wf_out)
        self.tb.unlock()
        self.tb.run()

        wf_out.close()

        # Test file validity and read data.
        try:
            # In
            with wave.open(infile, 'rb') as w_in:
                in_params = w_in.getparams()
                data_in = wav_read_frames(w_in)
            # Out
            with wave.open(outfile, 'rb') as w_out:
                out_params = w_out.getparams()
                data_out = wav_read_frames(w_out)
        except BaseException:
            raise AssertionError('Invalid WAV file')

        # Params must be equal except in size:
        expected_params = in_params._replace(nframes=2 * in_params.nframes)
        self.assertEqual(out_params, expected_params)

        # Part 1
        self.assertEqual(data_in, data_out[:len(data_in)])

        # Part 2
        self.assertEqual(data_in, data_out[len(data_in):2 * len(data_in)])

        os.remove(outfile)

    def test_read_wav(self):
        expected_len = 4

        src = blocks.wavfile_source(g_in_file_normal)
        dst = blocks.vector_sink_f()
        self.tb.connect(src, dst)
        self.tb.run()

        result = dst.data()

        self.assertEqual(len(result), expected_len)

    def test_read_wav_repeat(self):
        expected_len = 4
        repeats = 100

        src = blocks.wavfile_source(g_in_file_normal, repeat=True)
        head = blocks.head(gr.sizeof_float, expected_len * repeats)
        dst = blocks.vector_sink_f()
        self.tb.connect(src, head, dst)
        self.tb.run()

        result = dst.data()

        self.assertEqual(len(result), expected_len * repeats)
        for i in range(1, repeats):
            offset = i * expected_len
            self.assertEqual(result[offset:offset + expected_len], result[0:expected_len])

    def test_read_wav_1024(self):
        for expected_len in range(1024, 32768, 1024):
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                with wave.open(tf.name, "w") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(8000)
                    wf.writeframes(bytes([0, 0] * expected_len))

                self.tb = gr.top_block()
                src = blocks.wavfile_source(tf.name)
                dst = blocks.vector_sink_f()
                self.tb.connect(src, dst)
                self.tb.run()

                result = dst.data()

                del src
                del self.tb

                self.assertEqual(len(result), expected_len)

            os.unlink(tf.name)

    @gr_unittest.skip("skipped due to bug in libsndfile < 1.2.1")
    def test_read_mp3(self):
        expected_len = 2304

        src = blocks.wavfile_source(g_in_file_mp3)
        dst = blocks.vector_sink_f()
        self.tb.connect(src, dst)
        self.tb.run()

        result = dst.data()

        self.assertEqual(len(result), expected_len)

    @gr_unittest.skip("skipped due to bug in libsndfile < 1.2.1")
    def test_read_mp3_repeat(self):
        expected_len = 2304
        repeats = 5

        src = blocks.wavfile_source(g_in_file_mp3, repeat=True)
        head = blocks.head(gr.sizeof_float, expected_len * repeats)
        dst = blocks.vector_sink_f()
        self.tb.connect(src, head, dst)
        self.tb.run()

        result = dst.data()

        self.assertEqual(len(result), expected_len * repeats)
        for i in range(1, repeats):
            offset = i * expected_len
            self.assertEqual(result[offset:offset + expected_len], result[0:expected_len])

    # Tests for set_begin_tag()

    def _make_ramp_wav(self, n_frames, n_chans=1):
        """Write a 16-bit WAV file whose samples are all different within a
        pass: channel 0 holds 1..n_frames, channel 1 the negated values."""
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            name = tf.name
        values = []
        for frame in self._ramp(n_frames, n_chans):
            values += frame
        with wave.open(name, "w") as wf:
            wf.setnchannels(n_chans)
            wf.setsampwidth(2)
            wf.setframerate(8000)
            wf.writeframes(struct.pack("<%dh" % len(values), *values))
        self.addCleanup(os.unlink, name)
        return name

    @staticmethod
    def _ramp(n_frames, n_chans):
        return [[(k + 1) * (-1) ** c for c in range(n_chans)]
                for k in range(n_frames)]

    def _expected_channel(self, n_frames, n_chans, chan, n_items):
        """What the source outputs on chan for a ramp file, repeated"""
        one_pass = [frame[chan] / 32768.0
                    for frame in self._ramp(n_frames, n_chans)]
        return (one_pass * (n_items // n_frames + 1))[:n_items]

    def _check_begin_tags(self, tags, n_items, file_len, first_pass=0,
                          key="file_begin"):
        """Every pass from first_pass up to the end of the stream must carry
        exactly one tag on its first sample, valued with the pass index, and
        with the given key (not checked if None)."""
        last_pass = (n_items - 1) // file_len
        self.assertEqual([t.offset for t in tags],
                         [k * file_len
                          for k in range(first_pass, last_pass + 1)])
        for tag in tags:
            if key is not None:
                self.assertEqual(pmt.symbol_to_string(tag.key), key)
            self.assertEqual(pmt.to_long(tag.value), tag.offset // file_len)

    def test_begin_tag_default_off(self):
        for repeat in (False, True):
            self.tb = gr.top_block()
            src = blocks.wavfile_source(g_in_file_normal, repeat)
            head = blocks.head(gr.sizeof_float, 4 * 10)
            dst = blocks.vector_sink_f()
            self.tb.connect(src, head, dst)
            self.tb.run()
            self.assertEqual(len(dst.data()), 40 if repeat else 4)
            self.assertEqual(len(dst.tags()), 0)

    def test_begin_tag_disabled(self):
        src = blocks.wavfile_source(g_in_file_normal, True)
        src.set_begin_tag(pmt.intern("file_begin"))
        src.set_begin_tag(pmt.PMT_NIL)
        head = blocks.head(gr.sizeof_float, 4 * 10)
        dst = blocks.vector_sink_f()
        self.tb.connect(src, head, dst)
        self.tb.run()
        self.assertEqual(len(dst.tags()), 0)

    def test_begin_tag_invalid_key(self):
        src = blocks.wavfile_source(g_in_file_normal, True)
        src.set_begin_tag(pmt.intern("file_begin"))
        with self.assertRaises(TypeError):
            src.set_begin_tag(None)
        for bad_key in (pmt.from_long(1), pmt.PMT_T,
                        pmt.cons(pmt.intern("a"), pmt.intern("b"))):
            with self.assertRaises(ValueError):
                src.set_begin_tag(bad_key)

        # A rejected key leaves the previous one in place
        head = blocks.head(gr.sizeof_float, 4 * 3)
        dst = blocks.vector_sink_f()
        self.tb.connect(src, head, dst)
        self.tb.run()
        self._check_begin_tags(dst.tags(), 4 * 3, 4)

    def test_begin_tag_no_repeat(self):
        src = blocks.wavfile_source(g_in_file_normal)
        src.set_begin_tag(pmt.intern("file_begin"))
        dst = blocks.vector_sink_f()
        self.tb.connect(src, dst)
        self.tb.run()

        self.assertEqual(len(dst.data()), 4)
        self._check_begin_tags(dst.tags(), 4, 4)

    def test_begin_tag_repeat(self):
        passes = 3
        # Shorter than, equal to, and around multiples of the 1024 item
        # read size of the block
        for file_len in (1, 4, 1023, 1024, 1025, 2048):
            infile = self._make_ramp_wav(file_len)
            n_items = file_len * passes
            self.tb = gr.top_block()
            src = blocks.wavfile_source(infile, True)
            src.set_begin_tag(pmt.intern("file_begin"))
            head = blocks.head(gr.sizeof_float, n_items)
            dst = blocks.vector_sink_f()
            self.tb.connect(src, head, dst)
            self.tb.run()

            self.assertFloatTuplesAlmostEqual(
                self._expected_channel(file_len, 1, 0, n_items), dst.data())
            self._check_begin_tags(dst.tags(), n_items, file_len)

    def test_begin_tag_all_outputs(self):
        file_len = 1500
        n_items = 2 * file_len
        infile = self._make_ramp_wav(file_len, n_chans=2)

        src = blocks.wavfile_source(infile, True)
        src.set_begin_tag(pmt.intern("file_begin"))
        dsts = []
        for chan in range(2):
            head = blocks.head(gr.sizeof_float, n_items)
            dst = blocks.vector_sink_f()
            self.tb.connect((src, chan), head, dst)
            dsts.append(dst)
        self.tb.run()

        # Each output carries its own channel (not swapped, not duplicated)
        # and the same tags
        for chan, dst in enumerate(dsts):
            self.assertFloatTuplesAlmostEqual(
                self._expected_channel(file_len, 2, chan, n_items), dst.data())
            self._check_begin_tags(dst.tags(), n_items, file_len)

        # Only the first output connected
        self.tb = gr.top_block()
        src = blocks.wavfile_source(infile, True)
        src.set_begin_tag(pmt.intern("file_begin"))
        head = blocks.head(gr.sizeof_float, n_items)
        dst = blocks.vector_sink_f()
        self.tb.connect((src, 0), head, dst)
        self.tb.run()
        self.assertFloatTuplesAlmostEqual(
            self._expected_channel(file_len, 2, 0, n_items), dst.data())
        self._check_begin_tags(dst.tags(), n_items, file_len)

    def _run_key_change(self, initial_key):
        """Run a repeating source whose begin tag key is set to "begin_b" by
        a block downstream, once the item at change_at has reached it."""
        file_len = 1000
        change_at = 3 * file_len + file_len // 2  # in the middle of pass 3
        infile = self._make_ramp_wav(file_len)

        src = blocks.wavfile_source(infile, True)
        src.set_begin_tag(initial_key)
        # Upper bound on the stream, so that the flowgraph ends even if no
        # "begin_b" tag ever shows up
        head = blocks.head(gr.sizeof_float, change_at + 1000 * file_len)
        changer = _begin_tag_changer(src, pmt.intern("begin_b"), change_at,
                                     stop_after=2 * file_len)
        dst = blocks.vector_sink_f()
        self.tb.connect(src, head, changer, dst)
        self.tb.run()

        self.assertTrue(changer.changed)
        self.assertIsNotNone(changer.first_new_tag,
                             "no begin_b tag before the end of the stream")
        data = dst.data()
        self.assertFloatTuplesAlmostEqual(
            self._expected_channel(file_len, 1, 0, len(data)), data)
        return file_len, change_at, data, dst.tags()

    # Limitation of the two tests below: the pass that first carries the new
    # key depends on how far the source had read ahead when set_begin_tag()
    # was called, which the scheduler decides. The tests do not, and cannot
    # without reading the source's state from another thread, check that it
    # is the first pass that started after the call. They check what does
    # not depend on timing: the passes read before the call keep the old
    # setting, the change happens at the start of a pass, and every later
    # pass up to the end of the stream carries the new key.

    def test_begin_tag_key_changed_while_running(self):
        file_len, change_at, data, tags = self._run_key_change(
            pmt.intern("begin_a"))

        # One tag on every pass, including the last one of the stream
        self._check_begin_tags(tags, len(data), file_len, key=None)
        keys = [pmt.symbol_to_string(t.key) for t in tags]
        n_old = keys.count("begin_a")
        self.assertEqual(keys, ["begin_a"] * n_old +
                         ["begin_b"] * (len(keys) - n_old))
        # Passes 0 to 3 had started before the call, pass 3 was in progress
        self.assertGreaterEqual(n_old * file_len, change_at)
        self.assertGreaterEqual(len(keys) - n_old, 2)

    def test_begin_tag_enabled_while_running(self):
        file_len, change_at, data, tags = self._run_key_change(pmt.PMT_NIL)

        first_pass = tags[0].offset // file_len
        # No tag on the passes that had started before the call ...
        self.assertGreaterEqual(first_pass * file_len, change_at)
        # ... then one on every pass, including the last one of the stream
        self._check_begin_tags(tags, len(data), file_len, first_pass,
                               key="begin_b")
        self.assertGreaterEqual(len(tags), 2)


class _begin_tag_changer(gr.sync_block):
    """Pass samples through. Once the item at offset change_at reaches this
    block, call set_begin_tag(key) on the source. Once a tag with that key
    arrives, pass stop_after more items and then end the flowgraph."""

    def __init__(self, src, key, change_at, stop_after):
        gr.sync_block.__init__(self, name="begin_tag_changer",
                               in_sig=[numpy.float32],
                               out_sig=[numpy.float32])
        self.src = src
        self.key = key
        self.change_at = change_at
        self.stop_after = stop_after
        self.changed = False
        self.first_new_tag = None
        self.stop_at = None

    def work(self, input_items, output_items):
        start = self.nitems_read(0)
        n = len(input_items[0])
        if self.stop_at is not None and start >= self.stop_at:
            return -1
        if not self.changed and start + n > self.change_at:
            self.src.set_begin_tag(self.key)
            self.changed = True
        if self.changed and self.stop_at is None:
            for tag in self.get_tags_in_window(0, 0, n):
                if pmt.eq(tag.key, self.key):
                    self.first_new_tag = tag.offset
                    self.stop_at = tag.offset + self.stop_after
                    break
        if self.stop_at is not None:
            n = min(n, self.stop_at - start)
        output_items[0][:n] = input_items[0][:n]
        return n


def wav_read_frames(w):
    import struct
    # grouper from itertools recipes.
    def grouper(iterable, n): return list(zip(* ([iter(iterable)] * n)))
    assert w.getsampwidth() == 2  # Assume 16 bits
    return [
        struct.unpack('h', bytes(frame_g))[0]
        for frame_g in grouper(w.readframes(w.getnframes()), 2)
    ]


if __name__ == '__main__':
    gr_unittest.run(test_wavefile)
