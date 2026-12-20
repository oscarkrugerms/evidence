import hashlib,io,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import updates

EXE="Evidence-99.0.0-win64-setup.exe"
DATA=b"MZ"+b"test executable not real"
DIGEST=hashlib.sha256(DATA).hexdigest()
MANIFEST=(DIGEST+" *"+EXE+"\n").encode()
def asset(name,data):
    return {"name":name,"state":"uploaded","size":len(data),
            "browser_download_url":updates.asset_url("v99.0.0",name),
            "digest":"sha256:"+hashlib.sha256(data).hexdigest()}
def release():
    return {"tag_name":"v99.0.0","draft":False,"prerelease":False,
            "assets":[asset(EXE,DATA),asset("SHA256SUMS.txt",MANIFEST)]}
class Response(io.BytesIO):
    def __init__(self,data,url):super().__init__(data);self.url=url
    def geturl(self):return self.url
def fetch(req,timeout):
    return Response(MANIFEST if req.full_url.endswith(".txt") else DATA,req.full_url)

class UpdateTests(unittest.TestCase):
    def test_valid_download(self):
        r=updates.select_release([release()])
        self.assertTrue(updates.downloadable(r))
        with tempfile.TemporaryDirectory() as t:
            p,h=updates.download(r,t,fetch,require_signature=False)
            self.assertEqual(p.read_bytes(),DATA);self.assertEqual(h,DIGEST)
    def test_bad_asset_url(self):
        r=release();r["assets"][0]["browser_download_url"]="https://evil.invalid/a.exe"
        self.assertFalse(updates.downloadable(updates.select_release([r])))
    def test_sha_mismatch(self):
        r=updates.select_release([release()])
        def bad(req,timeout):
            return Response(MANIFEST if req.full_url.endswith(".txt") else b"MZ"+b"x"*(len(DATA)-2),req.full_url)
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaisesRegex(ValueError,"SHA-256"):updates.download(r,t,bad,require_signature=False)
            self.assertEqual(list(Path(t).iterdir()),[])
    def test_redirect(self):
        self.assertTrue(updates.allowed_url("https://release-assets.githubusercontent.com/a?x=1"))
        for url in ["http://github.com/a","https://github.com.evil.invalid/a","https://github.com@evil.invalid/a","https://github.com:444/a","file:///a"]:
            self.assertFalse(updates.allowed_url(url),url)
        with self.assertRaises(ValueError):
            updates.Redirects().redirect_request(None,None,302,"",{},"https://evil.invalid/a")
        with self.assertRaises(ValueError):
            updates.Redirects(api=True).redirect_request(None,None,302,"",{},updates.API)
    def test_incomplete_and_cancel(self):
        r=updates.select_release([release()])
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(InterruptedError):updates.download(r,t,fetch,cancelled=lambda:True,require_signature=False)
            def short(req,timeout):return Response(b"x",req.full_url)
            with self.assertRaisesRegex(ValueError,"incompleto"):updates.download(r,t,short,require_signature=False)
            self.assertFalse(list(Path(t).iterdir()))
    def test_manifest_exact(self):
        self.assertEqual(updates.manifest_hash(MANIFEST,EXE),DIGEST)
        for bad in (MANIFEST+MANIFEST,MANIFEST.replace(EXE.encode(),b"other.exe"),b"invalid"):
            with self.assertRaises(ValueError):updates.manifest_hash(bad,EXE)
    def test_no_downgrade_or_preview(self):
        r=release();r["prerelease"]=True
        self.assertIsNone(updates.select_release([r]))
        r["prerelease"]=False;r["tag_name"]="v2.4.1"
        self.assertIsNone(updates.select_release([r]))
    def test_github_digest(self):
        r=release();r["assets"][0]["digest"]="sha256:"+"0"*64
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaisesRegex(ValueError,"GitHub"):updates.download(updates.select_release([r]),t,fetch,require_signature=False)
    def test_oversized(self):
        r=release();r["assets"][0]["size"]=updates.MAX_INSTALLER+1
        self.assertFalse(updates.downloadable(updates.select_release([r])))
    @unittest.skipUnless(__import__('os').name=='nt',"Validação PowerShell somente Windows")
    def test_powershell_helper_parses(self):
        import subprocess,os
        ps=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
        script=Path(__file__).resolve().parent.parent/"Atualizar-Evidence.ps1"
        env=dict(os.environ,EVIDENCE_TEST_SCRIPT=str(script))
        subprocess.run([str(ps),"-NoProfile","-NonInteractive","-Command",
            "$t=$null;$e=$null;[System.Management.Automation.Language.Parser]::ParseFile($env:EVIDENCE_TEST_SCRIPT,[ref]$t,[ref]$e)|Out-Null;if($e.Count){$e|Out-String|Write-Host;exit 1}"],env=env,check=True,timeout=30)
