import unittest
from unittest.mock import patch

import update_casks as updater


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.text = f'''cask "ayugram" do
{updater.MARKER}
  version "7.0.9"
  sha256 "{'a' * 64}"
  url "https://github.com/AyuGram/AyuGramDesktop/releases/download/v#{{version}}/AyuGram.dmg"
end
'''
        self.asset = dict(name="AyuGram.dmg", state="uploaded", digest="sha256:" + "b" * 64,
                          browser_download_url="https://github.com/AyuGram/AyuGramDesktop/releases/download/v7.0.10/AyuGram.dmg")
        self.release = dict(tag_name="v7.0.10", draft=False, prerelease=False, assets=[self.asset])
        self.latest = self.enterContext(patch.object(updater, "latest", return_value=self.release))
        self.download = self.enterContext(patch.object(updater, "checksum", return_value="b" * 64))

    def test_update_then_noop(self):
        new = updater.updated(self.text)
        self.assertEqual(new, self.text.replace("7.0.9", "7.0.10").replace("a" * 64, "b" * 64))
        self.assertEqual(updater.updated(new), new)
        self.download.assert_called_once_with(self.asset["browser_download_url"])

    def test_skip_manual(self):
        manual = self.text.replace(updater.MARKER, "")
        self.assertEqual(updater.updated(manual), manual)
        self.latest.assert_not_called()

    def test_refuse_changed_asset(self):
        with self.assertRaisesRegex(ValueError, "Asset changed"):
            updater.updated(self.text.replace("7.0.9", "7.0.10"))

    def test_refuse_wrong_download(self):
        self.download.return_value = "c" * 64
        with self.assertRaisesRegex(ValueError, "mismatch"):
            updater.updated(self.text)

    def test_refuse_unexpected_url(self):
        self.asset["browser_download_url"] = "https://example.org/AyuGram.dmg"
        with self.assertRaisesRegex(ValueError, "unexpected asset"):
            updater.updated(self.text)
        self.download.assert_not_called()

    def test_refuse_unexpected_releases(self):
        for change in (dict(prerelease=True), dict(draft=True), dict(tag_name="v7.0.8"),
                       dict(tag_name='v7.0.10"'), dict(assets=[])):
            self.latest.return_value = self.release | change
            with self.subTest(change=change), self.assertRaises(ValueError):
                updater.updated(self.text)
        self.download.assert_not_called()
