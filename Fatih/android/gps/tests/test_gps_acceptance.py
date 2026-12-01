import datetime as dt
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gps_acceptance as a

class TestPolicy(unittest.TestCase):
    def base(self):
        return dict(time_wall_clock_used_for_estimate=False,time_is_authoritative_utc=False,
            time_accuracy_bound_ms=None,time_last_verified_sync_age_ms=None,
            time_quality='NMEA_TIME_UNVERIFIED',time_estimate_usable=True,
            time_estimated_utc='2026-11-28T11:32:41.000Z',time_anchor_gps_utc='2026-11-28T11:32:40.830Z',
            time_anchor_raw_utc='2007-04-14T11:32:40.830Z',time_rollover_weeks=1024,time_anchor_age_ms=170,
            time_source='NMEA_MONOTONIC',time_anchor_origin='RMC_V')
    def check(self,s):return a.check_time_policy(s,dt.datetime(2026,11,28,11,32,41,tzinfo=dt.timezone.utc))
    def test_void_nmea(self):self.assertEqual(self.check(self.base()),0)
    def test_wrong_rollover(self):
        s=self.base();s['time_rollover_weeks']=0
        with self.assertRaises(a.Blocked):self.check(s)
    def test_wrong_age(self):
        s=self.base();s['time_anchor_age_ms']=5
        with self.assertRaises(a.Blocked):self.check(s)
    def test_false_authority(self):
        s=self.base();s['time_is_authoritative_utc']=True
        with self.assertRaises(a.Blocked):self.check(s)
    def test_no_rtc(self):
        s=self.base();s['time_wall_clock_used_for_estimate']=True
        with self.assertRaises(a.Blocked):self.check(s)
    def test_unavailable(self):
        s=self.base();s.update(time_quality='UNAVAILABLE',time_estimated_utc=None,time_estimate_usable=False)
        self.assertIsNone(self.check(s))
    def test_stale_nmea(self):
        s=self.base();s.update(time_anchor_age_ms=11000,time_estimated_utc='2026-11-28T11:32:51.830Z')
        with self.assertRaises(a.Blocked):self.check(s)
    def test_identity(self):
        s={'boot_id':'a','system_server_pid':1,'system_server_start_ticks':2}
        self.assertEqual(a.classify_identity(s,{**s,'system_server_start_ticks':3}),'FRAMEWORK_RESTART')
        self.assertEqual(a.classify_identity(s,{**s,'boot_id':'b'}),'KERNEL_RESTART')
if __name__=='__main__':unittest.main()
