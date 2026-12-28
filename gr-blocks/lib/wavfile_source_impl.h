/* -*- c++ -*- */
/*
 * Copyright 2004,2008,2013,2020 Free Software Foundation, Inc.
 *
 * This file is part of GNU Radio
 *
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 */

#ifndef INCLUDED_GR_WAVFILE_SOURCE_IMPL_H
#define INCLUDED_GR_WAVFILE_SOURCE_IMPL_H

#include <gnuradio/blocks/wavfile.h>
#include <gnuradio/blocks/wavfile_source.h>
#include <sndfile.h> // for SNDFILE
#include <atomic>

namespace gr {
namespace blocks {

class wavfile_source_impl : public wavfile_source
{
private:
    SNDFILE* d_fp;
    bool d_repeat;

    wav_header_info d_h;
    std::vector<float> d_buffer;

    // True while the next item produced is the first one of a pass
    bool d_file_begin = true;
    long d_repeat_cnt = 0; // saturates at the largest long
    bool d_repeat_cnt_saturated = false;
    pmt::pmt_t d_add_begin_tag = pmt::PMT_NIL; // guarded by d_setlock
    // d_add_begin_tag != PMT_NIL, readable without taking d_setlock
    std::atomic<bool> d_begin_tag_enabled{ false };

    void add_begin_tags(int n_out_chans, int produced);

    static constexpr int s_items_size = 1024;
    static constexpr int s_max_channels = 24;

public:
    wavfile_source_impl(const char* filename, bool repeat);
    ~wavfile_source_impl() override;

    unsigned int sample_rate() const override { return d_h.sample_rate; };

    int bits_per_sample() const override { return d_h.bytes_per_sample * 8; };

    int channels() const override { return d_h.nchans; };

    void set_begin_tag(pmt::pmt_t val) override;

    int work(int noutput_items,
             gr_vector_const_void_star& input_items,
             gr_vector_void_star& output_items) override;
};

} /* namespace blocks */
} /* namespace gr */

#endif /* INCLUDED_GR_WAVFILE_SOURCE_IMPL_H */
