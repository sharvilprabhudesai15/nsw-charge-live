import unittest
from src.station_labels import station_label
class StationLabelTests(unittest.TestCase):
    def test_missing_names_use_address(self):
        for missing in [None,float('nan'),'nan','NaN','<NA>','null','  ']:
            self.assertEqual(station_label({'station_name':missing,'station_address':'93 Byamee St, Dapto NSW 2530','station_id':'loc_test'}),'93 Byamee St, Dapto NSW 2530')
    def test_existing_name_is_preserved(self):
        self.assertEqual(station_label({'station_name':'Named station','station_address':'Address'}),'Named station')
    def test_id_is_last_resort(self):
        self.assertEqual(station_label({'station_name':'nan','station_id':'loc_test'}),'loc_test')
if __name__=='__main__': unittest.main()
