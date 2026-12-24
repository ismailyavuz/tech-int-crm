import unittest

from iletisim import email_dogrula, gsm_dogrula


class Gsm(unittest.TestCase):
    def test_gecerli_yazimlar_ayni_sonucu_verir(self):
        for t in ("+90 537 606 38 95", "+905376063895", "00905376063895", "905376063895",
                  "0537 606 38 95", "5376063895", "0 (537) 606-38-95"):
            self.assertEqual(gsm_dogrula(t), ("+905376063895", None), t)

    def test_gecersizler(self):
        for t, h in (("", "BOS"), (None, "BOS"), ("+49 151 2345 6789", "GSM_TR_DEGIL"), ("0212 555 12 34", "GSM_DEGIL"),
                     ("0850 222 00 00", "GSM_DEGIL"), ("0537 606 38 9", "GSM_HANE_SAYISI"),
                     ("+90 537 606 38 955", "GSM_HANE_SAYISI"), ("0537 606 38 95 dahili 2", "GSM_GECERSIZ_KARAKTER"),
                     ("0555 000 00 00", "GSM_SAHTE")):
            self.assertEqual(gsm_dogrula(t), ("", h), t)


class Email(unittest.TestCase):
    def test_gecerli(self):
        self.assertEqual(email_dogrula(" CEM.YILDIZ@GMAIL.COM "), ("cem.yildiz@gmail.com", None))
        self.assertEqual(email_dogrula("a+b@alt.ornek.com.tr"), ("a+b@alt.ornek.com.tr", None))

    def test_gecersiz(self):
        for e in ("a", "a@b", "a@@b.com", "a..b@c.com", ".a@c.com", "a@-c.com", "a b@c.com", "a@c.com,d@e.com",
                  "ayşe@ornek.com", "a@c..com", "x" * 65 + "@c.com"):
            self.assertEqual(email_dogrula(e), ("", "EMAIL_BICIMI_GECERSIZ"), e)


if __name__ == "__main__":
    unittest.main()
