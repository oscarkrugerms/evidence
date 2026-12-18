"""Regression tests for the direct Python GUI and Windows distribution."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import install_evidence as installer
import start_gui
ROOT=Path(__file__).resolve().parents[1]

class Launch(unittest.TestCase):
    def test_wrapper_routes_verifier(self):
        fake=SimpleNamespace(cli=lambda: 0)
        with patch.dict(sys.modules, {'evidence_gui':fake}), patch.object(sys,'argv',['start_gui.py','--verificador','--smoke']):
            self.assertEqual(start_gui.main(),0)

    def test_manifest(self):
        self.assertIn('start_gui.py',installer.FILES)
        self.assertIn('Evidence.exe',installer.LEGACY)
        self.assertNotIn('Evidence.exe',installer.GENERATED)
        self.assertTrue(all((ROOT/n).is_file() for n in installer.FILES))

    def test_direct_commands(self):
        for name in ('Abrir-Evidence.cmd','Verificador-Evidence.cmd','Atualizar-Evidence.ps1'):
            s=(ROOT/name).read_text(encoding='utf-8')
            self.assertIn('pythonw.exe',s)
            self.assertIn('start_gui.py',s)
            self.assertNotIn('Evidence.exe',s)

if __name__=='__main__': unittest.main()
