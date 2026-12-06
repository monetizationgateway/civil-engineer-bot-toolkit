# regional/ - optional tools outside the US core

Not used by the US skills. Kept for owners who work under other codes.

- `india_is/is10262_mix.py` - concrete mix design to IS 10262:2019 (selftest reproduces the Annex A example: cement 412, water 148, FA 649 vs 648, CA 1235 vs 1234 kg/m3; Fig. 1 w/c digitised by eye, +/-1 N/mm2).
- `india_is/is875_loads.py` - IS 875 dead / imposed / wind (pass the basic wind speed with `--vb`; the default 50 m/s is a placeholder). Amendments 1-2 to Part 3 not checked.
- `india_is/bbs.py` - bar bending schedule (hand-checked: 16 mm = 1.580 kg/m, 12 mm = 0.889 kg/m, stirrup cut length 852 mm for a 230x300 beam, cover 30). Bend deductions are site practice, not quoted from code text.
- `dewats/dewats_sizing.py` - decentralised wastewater treatment (settler/septic, ABR, anaerobic filter, planted gravel filter) after Sasse (1998) and Gutterer et al. (2009). Differs from Sasse Tab. 23 by 1.2 points of COD removal (33.8 % vs 35 %).

All outputs are screening-level; a licensed engineer under the local code must design and sign.
